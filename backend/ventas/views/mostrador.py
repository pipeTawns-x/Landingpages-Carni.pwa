"""The sale at the counter of the panel (/panel/ventas/): list, cart, process, order detail.

The views list the products, add them to a cart and process the order. Those three steps work
on the real catalogue: every number comes from the Postgres functions of the store
(`ventas.services`), the cart in the session holds only what the staff asked for, and the store
creates the order, already paid if charged at the counter (`register_staff_sale`). Django keeps
a copy of the sale, its ticket and its order (`order_manager.services.record_counter_order`).

Every panel route is wrapped in `panel_admin_required` first and then in the check of its HTTP
method, so a visitor without a panel session is sent to the access bridge whatever the method.
"""

import json
import logging
import re

from django.contrib import messages
from django.db import DatabaseError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST, require_safe

from clientes.models import Cliente
from cuentas import equipo
from order_manager.services import record_counter_order
from panel.access import PANEL_SESSION_KEY, panel_admin_required
from ventas import cart, catalog, checkout_total, domain, historial, negocio, services
from ventas.forms import CartLineForm, OrderForm
from ventas.forms_mostrador import CajaOrderForm
from ventas.models import PanelOrder, ShopSettings, assignees_for
from ventas.puntos_telefono import (
    InvalidPhone,
    award_phone_points,
    confirmed_account,
    find_account_by_phone,
    mask_phone,
    normalize_phone,
    sign_account_match,
)
from ventas.ventana import DeliveryWindow
from ventas.views.comun import (
    BodyRefused,
    currency_of,
    json_body,
    listing,
    modes_of,
    store_quote_rows,
    with_contents,
    with_labels,
)

SALE_PER_PAGE = 30

logger = logging.getLogger("ventas.mostrador")


def _ticket_customer(request):
    """The customer the open ticket is for, or None when nobody was chosen or was erased since."""
    chosen = cart.customer_id(request.session)
    return Cliente.objects.filter(pk=chosen).first() if chosen else None


def _blank_order(currency, customer):
    """The order form of a ticket still open, with the data of its customer already in it."""
    initial = {"currency": currency}
    if customer:
        initial.update(customer_name=customer.nombre, customer_phone=customer.whatsapp)
    return OrderForm(initial=initial)


def _sale_context(request, currency, order_form=None):
    store, _ = negocio.current()
    lines = cart.lines(request.session)
    rows, quote, currency, blocked = store_quote_rows(request, lines, currency)
    products = {
        product.pk: product
        for product in catalog.active_products().filter(
            pk__in=[r["line"]["product_id"] for r in rows]
        )
    }
    for row in rows:
        product = products.get(row["line"]["product_id"])
        row["product"] = product
        row["modes"] = modes_of(product) if product else []
        row["unit_choices"] = domain.UNITS
        row["warnings"] = [
            domain.WARNING_MESSAGES.get(code, code)
            for code in getattr(row.get("quote"), "warnings", [])
        ]
    context = listing(request, SALE_PER_PAGE)
    for product in context["page_obj"]:
        product.modes = modes_of(product)
        product.asks_thickness = catalog.asks_thickness(product)
    customer = _ticket_customer(request)
    context.update(
        rows=rows,
        quote=quote,
        currency=currency,
        blocked=blocked,
        customer=customer,
        order_form=order_form or _blank_order(currency, customer),
        units=domain.UNITS,
        delivery_labels=domain.DELIVERY_LABELS,
        channel_choices=[(c, domain.CHANNEL_LABELS[c]) for c in domain.STAFF_CHANNELS],
        payment_labels=domain.PAYMENT_LABELS,
        other_currency="MXN" if currency == "USD" else "USD",
        caja_config=json.dumps(
            {
                "currency": currency,
                "store": {
                    "name": store["nombre"],
                    "lines": list(store["direccion"]),
                    "phone": store["telefono"],
                },
                "channels": [[c, domain.CHANNEL_LABELS[c]] for c in domain.STAFF_CHANNELS],
                "payments": list(domain.PAYMENT_LABELS.items()),
                "deliveries": list(domain.DELIVERY_LABELS.items()),
                "customer": {"name": customer.nombre, "phone": customer.whatsapp}
                if customer
                else None,
                "privacy": reverse("ventas:privacidad"),
                "urls": {
                    "buscar": reverse("ventas:caja_buscar"),
                    "cliente": reverse("ventas:caja_cliente"),
                    "cuenta": reverse("ventas:caja_cuenta"),
                    "cotizar": reverse("ventas:caja_cotizar"),
                    "cobrar": reverse("ventas:caja_cobrar"),
                    "alta": reverse("clientes:alta"),
                },
            }
        ),
    )
    return context


@panel_admin_required
@require_safe
def nueva(request):
    currency = currency_of(request.GET.get("currency"))
    return render(request, "ventas/ventas.html", _sale_context(request, currency))


def _save_line(request, product, success_text):
    """Validate the form, ask the store whether the line can be sold, and keep it."""
    form = CartLineForm(request.POST)
    if not form.is_valid():
        messages.error(request, form.first_error())
        return False
    line = form.line_for(product.pk, amount_currency=domain.DEFAULT_CURRENCY)
    held = cart.lines(request.session)
    if cart.get(request.session, product.pk) is None and len(held) >= cart.MAX_LINES:
        messages.error(request, domain.ERROR_MESSAGES["too_many_lines"])
        return False
    try:
        checkout_total.quote_order(
            [checkout_total.from_session_line(line)], currency=domain.DEFAULT_CURRENCY
        )
    except checkout_total.QuoteRefused as refusal:
        messages.error(request, refusal.message)
        return False
    except services.GatewayUnavailable:
        messages.error(request, domain.UNAVAILABLE_MESSAGE)
        return False
    cart.put(request.session, line)
    messages.success(request, success_text.format(name=product.name))
    return True


@panel_admin_required
@require_POST
def carrito_agregar(request, pk):
    product = get_object_or_404(catalog.active_products(), pk=pk)
    _save_line(request, product, "{name} se agregó al carrito.")
    return redirect("ventas:nueva")


@panel_admin_required
@require_POST
def carrito_actualizar(request, pk):
    if cart.get(request.session, pk) is None:
        messages.warning(request, "Ese producto ya no estaba en el carrito.")
        return redirect("ventas:nueva")
    product = get_object_or_404(catalog.active_products(), pk=pk)
    _save_line(request, product, "Se actualizó {name}.")
    return redirect("ventas:nueva")


@panel_admin_required
@require_POST
def carrito_quitar(request, pk):
    if cart.remove(request.session, pk):
        messages.success(request, "Se quitó la línea del carrito.")
    else:
        messages.warning(request, "Ese producto ya no estaba en el carrito.")
    return redirect("ventas:nueva")


@panel_admin_required
@require_POST
def cliente_elegir(request, pk):
    """Put a customer registered at the counter on the open ticket."""
    cart.set_customer(request.session, get_object_or_404(Cliente, pk=pk).pk)
    return redirect("ventas:nueva")


@panel_admin_required
@require_POST
def cliente_quitar(request):
    cart.drop_customer(request.session)
    return redirect("ventas:nueva")


@panel_admin_required
@require_POST
def procesar(request):
    lines = cart.lines(request.session)
    if not lines:
        messages.error(request, "El carrito está vacío: agrega productos antes de procesar.")
        return redirect("ventas:nueva")

    form = OrderForm(request.POST)
    checks = []
    if form.is_valid():
        order = form.order_values()
        try:
            order_id, paid, checks = _sell_the_cart(request, lines, order)
        except checkout_total.QuoteRefused as refusal:
            messages.error(request, refusal.message)
        except services.GatewayError as error:
            messages.error(request, domain.message_for(error.code))
        except services.GatewayUnavailable:
            messages.error(request, domain.UNAVAILABLE_MESSAGE)
        except services.KeyReused:
            cart.renew_ticket_key(request.session)
            messages.error(request, KEY_REUSED_PAGE)
        else:
            if not checks:
                cart.clear(request.session)
                cart.drop_customer(request.session)
                request.session.save()
                # The sale is done; the empty cart is saved now, so it is not charged again.
                record_counter_order(cashier=request.user, order_id=order_id)
                messages.success(request, PAID_MESSAGE if paid else UNPAID_MESSAGE)
                return redirect("ventas:pedido_detalle", pk=order_id)

    currency = currency_of(form.data.get("currency"))
    context = _sale_context(request, currency, form)
    return render(request, "ventas/ventas.html", {**context, "checks": checks})


PAID_MESSAGE = "Venta cobrada."
UNPAID_MESSAGE = "Pedido guardado. Queda por cobrar."
# A refused key sells nothing; the plain form renews it, so the next submit is a new ticket.
KEY_REUSED_PAGE = (
    "Este ticket ya se registró con otros productos, canal o teléfono. Revisa en Pedidos antes "
    "de procesar otra vez."
)
KEY_REUSED_REGISTER = (
    "Este ticket ya se registró con otros productos, canal o teléfono. Revisa en Pedidos; para "
    "otra venta, recarga la página y empieza un ticket nuevo."
)
BAD_KEY_MESSAGE = "No se pudo leer la clave de este ticket. Recarga la página y vuelve a armarlo."


def _phone_mark(raw):
    """The phone as it tells two tickets apart: the same number however it was typed."""
    try:
        return normalize_phone(raw) or ""
    except InvalidPhone:
        return str(raw)


def _sell_the_cart(request, lines, order):
    """Sell the cart of the plain form. Return `(order_id, paid, checks)`.

    With `checks` nothing is sold yet: the ticket waits for the cashier to say it is right.
    """
    key = services.ticket_key(cart.ticket_key(request.session))
    mark = services.ticket_fingerprint(
        lines, order["channel"], _phone_mark(order["customer_phone"])
    )
    sold = services.sold_ticket(key, mark)
    if sold is not None:
        return sold.order_id, sold.paid, []
    items = checkout_total.lines_in(lines, order["currency"])
    if request.POST.get("reviewed") != "on":
        checks = _checks(_quote_for(items, order["currency"]))
        if checks:
            return None, False, checks
    order_id, paid, _ = services.register_ticket(
        key=key,
        fingerprint=mark,
        quote=None,
        items=items,
        staff_ref=request.session.get(PANEL_SESSION_KEY),
        **order,
    )
    return order_id, paid, []


def _lots_by_line(request, order_id):
    """The lots that served each line of the order, keyed by line number (1-based)."""
    try:
        rows = services.get_gateway().order_lots(order_id)
    except services.GatewayError as error:
        messages.error(request, domain.message_for(error.code))
        return {}
    except services.GatewayUnavailable:
        messages.error(request, domain.UNAVAILABLE_MESSAGE)
        return {}
    by_line = {}
    for row in rows:
        by_line.setdefault(row["line_no"], []).append(row)
    return by_line


@panel_admin_required
@require_safe
def pedido_detalle(request, pk):
    order = with_contents(with_labels(get_object_or_404(PanelOrder, pk=pk)))
    lots = _lots_by_line(request, order.pk)
    for number, line in enumerate(order.lines, start=1):
        line["lots"] = lots.get(number, [])
    order.amounts = historial.amounts(order)
    order.assignee = assignees_for([order.pk]).get(order.pk)
    window = DeliveryWindow.current()
    context = {
        "order": order,
        "equipo": list(equipo.activos()),
        # Only what is still to be delivered was promised for an hour.
        "promised_at": window.promised_at(order.created_at)
        if order.status in domain.OPEN_STATUSES
        else None,
        "is_late": window.is_late(order),
        "status_label": domain.status_label(order.status, order.delivery_type),
        "channel_label": domain.CHANNEL_LABELS.get(order.channel, order.channel),
        "payment_label": domain.PAYMENT_LABELS.get(order.payment_method or "", "Sin indicar"),
        "delivery_label": domain.DELIVERY_LABELS.get(order.delivery_type, order.delivery_type),
        "address": historial.address_of(order),
    }
    return render(request, "ventas/pedido_detalle.html", context)


# --- The cash register island: JSON beside the plain forms above, which keep working without JS.

SEARCH_MIN_CHARS = 2
SEARCH_LIMIT = 8
CUSTOMER_MIN_DIGITS = 3
CUSTOMER_LIMIT = 6
CUSTOMER_SCAN = 500
CAJA_BODY_LIMIT = 64 * 1024
PHONE_MESSAGE = "Escribe el teléfono de 10 dígitos."


def _product_row(product):
    """What the island needs to offer a product and estimate it: the columns the server reads."""
    spec = catalog.spec_of(product)
    return {
        "id": product.pk,
        "name": product.name,
        "category": product.category.name,
        # The price of today, and the list price apart when a discount lowers it.
        "price_per_kg": f"{product.current_price:.2f}",
        "list_price": None if product.sale_price is None else f"{product.price_per_kg:.2f}",
        "price_unit": product.price_unit,
        "unit_label": product.unit_label,
        "sale_modes": catalog.sale_modes(product),
        "asks_thickness": catalog.asks_thickness(product),
        "avg_piece_weight_kg": str(spec.avg_piece_weight_kg)
        if spec is not None and spec.avg_piece_weight_kg
        else None,
        "thickness_default_in": str(spec.thickness_default_in)
        if spec is not None and spec.thickness_default_in
        else None,
    }


@panel_admin_required
@require_safe
def caja_buscar(request):
    """Search the real catalogue while typing: two characters at least, eight products at most."""
    query = catalog.clean_query(request.GET.get("q", "")).strip()[: catalog.SEARCH_MAX_LENGTH]
    if len(query) < SEARCH_MIN_CHARS:
        return JsonResponse({"results": []})
    products, _ = catalog.filtered(catalog.active_products(), query, "")
    return JsonResponse({"results": [_product_row(p) for p in products[:SEARCH_LIMIT]]})


@panel_admin_required
@require_POST
def caja_cliente(request):
    """Look a customer up by phone among the customers of earlier orders (panel:clientes).

    The phone comes in the body, never in the address: addresses end up in logs and histories.
    """
    body, refusal = _json_request(request)
    if refusal:
        return refusal
    wanted = re.sub(r"\D", "", str(body.get("phone") or ""))
    if len(wanted) < CUSTOMER_MIN_DIGITS:
        return JsonResponse({"results": []})
    found, seen = [], set()
    rows = (
        PanelOrder.objects.exclude(customer_phone__isnull=True)
        .exclude(customer_phone="")
        .order_by("-created_at")
        .values_list("customer_name", "customer_phone")[:CUSTOMER_SCAN]
    )
    for name, phone in rows:
        key = ((name or "").strip(), phone.strip())
        if key in seen or wanted not in re.sub(r"\D", "", phone):
            continue
        seen.add(key)
        found.append({"name": key[0], "phone": key[1]})
        if len(found) == CUSTOMER_LIMIT:
            break
    return JsonResponse({"results": found})


@panel_admin_required
@require_POST
def caja_cuenta(request):
    """Find the web account registered with a phone, for the cashier to confirm it (R12).

    Answers the masked name and a signed token, never the account id or the full name: the phone
    of a profile is self-asserted, so the match is only a candidate until the customer confirms it.
    """
    body, refusal = _json_request(request)
    if refusal:
        return refusal
    try:
        phone = normalize_phone(body.get("phone"))
    except InvalidPhone:
        phone = None
    if phone is None:
        return JsonResponse({"errors": {"phone": PHONE_MESSAGE}}, status=422)
    match = find_account_by_phone(phone)
    if match is None:
        return JsonResponse({"found": False})
    return JsonResponse(
        {
            "found": True,
            "masked_name": match.masked_name,
            "token": sign_account_match(phone, match.id),
        }
    )


def _lines_of(raw):
    """Validate the lines the island sends. Return (cart lines, message of the first fault)."""
    if not isinstance(raw, list) or not raw:
        return [], "El ticket está vacío: agrega productos antes de cobrar."
    if len(raw) > cart.MAX_LINES:
        return [], domain.ERROR_MESSAGES["too_many_lines"]
    active = set(
        catalog.active_products()
        .filter(
            pk__in=[
                r.get("product_id")
                for r in raw
                if isinstance(r, dict) and isinstance(r.get("product_id"), int)
            ]
        )
        .values_list("pk", flat=True)
    )
    lines = []
    for number, item in enumerate(raw, start=1):
        product_id = item.get("product_id") if isinstance(item, dict) else None
        if product_id not in active:
            return [], f"Línea {number}: el producto ya no está disponible."
        # Only these keys are read: a price the browser adds is never a field.
        data = {
            key: "" if item.get(key) is None else str(item[key])
            for key in ("mode", "amount", "unit", "thickness_in", "note")
        }
        form = CartLineForm(data)
        if not form.is_valid():
            return [], f"Línea {number}: " + form.first_error().removeprefix(
                "No se agregó la línea: "
            )
        lines.append(form.line_for(product_id))
    return lines, ""


def _json_request(request):
    try:
        return json_body(request, CAJA_BODY_LIMIT), None
    except BodyRefused as refused:
        return None, JsonResponse(
            {"errors": {"body": "Solicitud no válida."}}, status=refused.status
        )


def _quote_for(lines, currency):
    items = [checkout_total.from_session_line(line) for line in lines]
    return checkout_total.quote_order(items, currency=currency)


def _kilos(weight):
    return f"{weight:,.3f}".rstrip("0").rstrip(".") + " kg"


def _checks(quote):
    """What the cashier should look at twice before charging, in words.

    The limits are the ones of Ajustes › Pedidos. The counter may sell more than them, so they
    refuse nothing here: they catch a slip of the finger (150 for 1.50) before it is charged.
    """
    rules = ShopSettings.current()
    heaviest, highest = rules.max_line_weight_kg, rules.order_max_mxn
    found = []
    if heaviest is not None:
        found += [
            f"{name}: {_kilos(one.weight_kg)} en una línea. Lo normal es hasta {_kilos(heaviest)}."
            for name, one in zip(quote.names, quote.lines, strict=True)
            if one.weight_kg > heaviest
        ]
    if highest is not None and quote.total_mxn > highest:
        found.append(f"El ticket suma ${quote.total_mxn:,.2f}. Lo normal es hasta ${highest:,.2f}.")
    return found


@panel_admin_required
@require_POST
def caja_cotizar(request):
    """The server's total of the ticket, for the live total of the island."""
    body, refusal = _json_request(request)
    if refusal:
        return refusal
    lines, fault = _lines_of(body.get("lines"))
    if fault:
        return JsonResponse({"errors": {"lines": fault}}, status=422)
    currency = currency_of(body.get("currency"))
    try:
        quote = _quote_for(checkout_total.lines_in(lines, currency), currency)
    except checkout_total.QuoteRefused as refused:
        return JsonResponse({"errors": {"lines": refused.message}}, status=422)
    except services.GatewayUnavailable:
        return JsonResponse({"errors": {"lines": domain.UNAVAILABLE_MESSAGE}}, status=503)
    return JsonResponse(_quote_answer(quote))


def _quote_answer(quote):
    """The numbers of the store: the live total of the ticket, and what is printed once charged."""
    store_quote = checkout_total.as_store_quote(quote)
    return {
        "total_mxn": str(store_quote.total_mxn),
        "discount_mxn": f"{sum(line.discount_mxn for line in store_quote.lines):.2f}",
        "checks": _checks(quote),
        "total_usd": None if store_quote.total_usd is None else str(store_quote.total_usd),
        "lines": [
            {
                "quantity_kg": str(line.quantity_kg),
                "pieces": line.pieces,
                "unit_price": str(line.unit_price),
                "line_total_mxn": str(line.line_total_mxn),
                "discount_mxn": f"{line.discount_mxn:.2f}",
            }
            for line in store_quote.lines
        ],
    }


@panel_admin_required
@require_POST
def caja_cobrar(request):
    """Charge the ticket: the same door as `procesar` (`register_staff_sale`), answering JSON.

    `paid` says whether the sale was left paid (the counter) or is still to be paid (WhatsApp).
    A ticket out of the ordinary (`_checks`) answers 409 with what to look at, until the cashier
    says it is right (`reviewed`).
    """
    body, refusal = _json_request(request)
    if refusal:
        return refusal
    try:
        key = services.ticket_key(body.get("sale_key"))
    except ValueError:
        return JsonResponse({"errors": {"lines": BAD_KEY_MESSAGE}}, status=422)
    mark = services.ticket_fingerprint(
        body.get("lines"), body.get("channel"), _phone_mark(body.get("customer_phone") or "")
    )
    # A ticket already sold is answered before anything else: what has changed in the store since
    # then must not turn its sale into an error.
    try:
        sold = services.sold_ticket(key, mark)
    except services.KeyReused:
        return JsonResponse({"errors": {"lines": KEY_REUSED_REGISTER}}, status=409)
    if sold is not None:
        return _charged(request, body, sold.order_id, sold.paid, sold.quote, repeated=True)
    lines, fault = _lines_of(body.get("lines"))
    form = CajaOrderForm({k: v for k, v in body.items() if k != "lines"})
    errors = {field: errs[0] for field, errs in form.errors.items()}
    if fault:
        errors["lines"] = fault
    if errors:
        return JsonResponse({"errors": errors}, status=422)
    currency = form.cleaned_data["currency"]
    try:
        lines = checkout_total.lines_in(lines, currency)
        quote = _quote_for(lines, currency)
    except checkout_total.QuoteRefused as refused:
        return JsonResponse({"errors": {"lines": refused.message}}, status=422)
    except services.GatewayUnavailable:
        return JsonResponse({"errors": {"lines": domain.UNAVAILABLE_MESSAGE}}, status=503)
    checks = [] if body.get("reviewed") is True else _checks(quote)
    if checks:
        return JsonResponse({"checks": checks}, status=409)
    try:
        order_id, paid, printed = services.register_ticket(
            key=key,
            fingerprint=mark,
            quote=_quote_answer(quote),
            items=lines,
            staff_ref=request.session.get(PANEL_SESSION_KEY),
            **form.order_values(),
        )
    except services.KeyReused:
        return JsonResponse({"errors": {"lines": KEY_REUSED_REGISTER}}, status=409)
    except services.GatewayError as error:
        return JsonResponse({"errors": {"lines": domain.message_for(error.code)}}, status=422)
    except services.GatewayUnavailable:
        return JsonResponse({"errors": {"lines": domain.UNAVAILABLE_MESSAGE}}, status=503)
    return _charged(request, body, order_id, paid, printed)


def _charged(request, body, order_id, paid, printed, *, repeated=False):
    """The success of a stored sale, the same for the first answer and for the ones after it."""
    from ventas.puntos_telefono import recorded_points

    # The sale is stored: from here on nothing may turn it into an error (see the service).
    record_counter_order(cashier=request.user, order_id=order_id)
    cart.drop_customer(request.session)
    answer = {
        "ok": True,
        "paid": paid,
        "order_url": reverse("ventas:pedido_detalle", args=[order_id]),
        "folio": _folio(order_id),
        "quote": printed,
    }
    phone = str(body.get("customer_phone") or "").strip()
    if body.get("wants_points") and phone:
        kept = recorded_points(order_id) if repeated else None
        answer["points"] = (
            {"outcome": kept.outcome, "points": kept.points}
            if kept
            else _award_points(
                order_id,
                phone,
                body,
                request.session.get(PANEL_SESSION_KEY),
            )
        )
    return JsonResponse(answer)


def _folio(order_id):
    """The number the ticket prints. The sale is stored: a failed read prints its code instead."""
    try:
        order = PanelOrder.objects.only("daily_number").filter(pk=order_id).first()
    except DatabaseError:
        logger.warning("counter: the number of a stored sale could not be read", exc_info=True)
        order = None
    return order.folio if order else str(order_id)[:8]


def _award_points(order_id, phone, body, staff_ref):
    """Points of the phone for a counter sale (a staff order never has a web account).

    The sale is already stored: whatever fails here is logged, with the phone masked, and
    the sale still answers success. The points go to a web account only when the cashier confirmed
    it with the customer (`account_confirmed` true plus the signed `account_token` of
    `caja_cuenta`, checked again here); in any other case they wait on the phone ledger.
    """
    try:
        total = PanelOrder.objects.values_list("total_mxn", flat=True).get(pk=order_id)
        account_id = None
        if body.get("account_confirmed") is True:
            account_id = confirmed_account(body.get("account_token"), phone)
        find_account = (lambda _phone: account_id) if account_id else None
        result = award_phone_points(
            order_id, phone, total, staff_ref=staff_ref, find_account=find_account
        )
    except Exception:  # noqa: BLE001 - nothing here may undo a stored sale
        try:
            shown = mask_phone(normalize_phone(phone) or "")
        except InvalidPhone:
            shown = "(invalid)"
        # Without the traceback: what it quotes may carry the whole phone.
        logger.warning(
            "Points of the phone %s were not awarded (order %s)", shown, order_id, exc_info=False
        )
        return {"outcome": "failed", "points": 0}
    return {"outcome": result.outcome, "points": result.points}
