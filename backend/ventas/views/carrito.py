"""The cart and the order of the public store: pick products, review the quote, place the order.

It is the M16 flow for the customer (list products, add them to a cart, process the order), on
the same pieces as the counter sale of the panel: the session cart holds only what was asked
(never a price), every number comes from `quote_cart`, and an order is born in the database.

The cart lives under its own session key, apart from the counter cart of the panel, so a staff
member selling at the counter and a customer browsing the store never share lines. Every page
works with plain forms (POST, redirect, GET); `static/tienda/carrito.js` only enhances the cart
page. A script that sends `Accept: application/json` gets the same writes as JSON instead of the
redirect (docs/datos/contrato-productos.md, section 5), under the same CSRF rule and the same
limit of writes per client. The catalogue that feeds it is `ventas.views.productos`.

The order form opens the card payment (rule 1: "no se levanta ningún pedido ... si no se paga"):
it stores only a checkout attempt through `ventas.payments.checkout.start_checkout` and sends the
customer to Stripe with a 303; the signed webhook gives birth to the paid order. No unpaid order
exists anywhere in Python (rule 1). Anonymous checkout is throttled per client IP and per session
(`CHECKOUT_THROTTLE_*` in settings).
"""

from django import forms
from django.conf import settings
from django.contrib import messages
from django.http import Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST, require_safe

from cuentas.identidad import cuenta_de
from ventas import cart, catalog, checkout_total, delivery, domain, services, shipping, throttle
from ventas.context_processors import bag_payload
from ventas.forms import CartLineForm, store_phone_validator
from ventas.models import DeliveryCode, DeliveryZone, PanelOrder
from ventas.throttle import client_ip
from ventas.views.comun import (
    BodyRefused,
    chosen_currency,
    currency_of,
    json_body,
    modes_of,
    store_quote_rows,
    wants_json,
)

PUBLIC_CART_KEY = cart.PUBLIC_SESSION_KEY
LAST_ORDER_KEY = "tienda_ultimo_pedido"
# The card checkout this session started; its order exists only once the webhook confirmed it.
LAST_ATTEMPT_KEY = "tienda_ultimo_intento"
# The paid attempt whose cart was already emptied (see `confirmado`).
SPENT_ATTEMPT_KEY = "tienda_intento_gastado"
STORE_CHANNEL = "web"
# What a customer reads where `domain.ERROR_MESSAGES` is worded for the staff.
STORE_MESSAGES = {
    "too_many_pending": (
        "Este teléfono ya tiene 3 pagos abiertos sin terminar. Termina uno de ellos o "
        "escríbenos por WhatsApp."
    ),
}
CARD_UNAVAILABLE = "El pago con tarjeta no está disponible por ahora. Inténtalo más tarde."
CARD_FAILED = "No pudimos abrir el pago con tarjeta. No se te cobró nada; intenta de nuevo."
THROTTLED_MESSAGE = (
    "Hiciste demasiados intentos de pedido en poco tiempo. "
    "Espera un rato e inténtalo de nuevo, o escríbenos por WhatsApp."
)
# Writes to the cart (add, update, remove) per client address and minute. Each one asks the
# store for a quote, so a script must not be able to hammer the database through them.
CART_WRITES_PER_MINUTE = 60
STORE_NOTE = "[Tienda en línea]"
NOTES_MAX = 450  # a margin under the 500 of the database once the marker above is prepended


def _slot(request):
    return cart.PublicSlot(request.session)


def public_lines(request):
    return cart.public_lines(request.session)


class StoreOrderForm(forms.Form):
    """The data of the customer. No price, no channel and no status: the browser names none."""

    customer_name = forms.CharField(
        max_length=120,
        error_messages={
            "required": "Escribe tu nombre.",
            "max_length": "El nombre es demasiado largo.",
        },
    )
    customer_phone = forms.CharField(
        max_length=20,
        validators=[store_phone_validator],
        error_messages={
            "required": "Escribe tu teléfono para avisarte de tu pedido.",
            "max_length": "El teléfono es demasiado largo.",
        },
    )
    delivery_type = forms.ChoiceField(
        choices=list(domain.DELIVERY_LABELS.items()),
        error_messages={
            "required": "Elige si recoges o quieres envío.",
            "invalid_choice": "Elige si recoges o quieres envío.",
        },
    )
    delivery_address = forms.CharField(max_length=300, required=False)
    # The delivery zone of `delivery_zones`; the one quote refuses a delivery without it.
    zone_id = forms.IntegerField(required=False, min_value=1)
    payment_method = forms.ChoiceField(
        choices=list(domain.PAYMENT_LABELS.items()),
        required=False,
        error_messages={"invalid_choice": "Elige una forma de pago de la lista."},
    )
    notes = forms.CharField(
        max_length=NOTES_MAX,
        required=False,
        error_messages={"max_length": "Las notas son demasiado largas."},
    )
    currency = forms.ChoiceField(choices=list(domain.CURRENCY_LABELS.items()))

    def clean(self):
        data = super().clean()
        if data.get("delivery_type") == "delivery" and not data.get("delivery_address"):
            self.add_error("delivery_address", "Un envío necesita la dirección de entrega.")
        return data


def line_data(post):
    """The fields of the line form with the ones that do not apply to the mode dropped.

    The forms of the store show the weight unit and the thickness together, so a customer who
    picks "por dinero" still sends a unit; that is not an error, it is just not used.
    """
    data = post.copy()
    mode = data.get("mode")
    if mode != "weight":
        data["unit"] = ""
    if mode != "pieces":
        data["thickness_in"] = ""
    return data


def _safe_next(request, default):
    """The page named in `next`, only when it is an absolute path of this site.

    A bare name such as `productos` has no scheme and no host, so the host check accepts it, and
    `redirect()` would then try to reverse it as a URL name and fail with a 500 (F-21).
    """
    target = request.POST.get("next", "")
    if not target.startswith("/") or target.startswith("//"):
        return default
    allowed = url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    )
    return target if allowed else default


def _refusal(line):
    """Ask the one quote of the server whether the line can be sold: (status, sentence) if not.

    The same `checkout_total.quote_order` that draws the cart and totals the charge, with the
    line in the currency it was typed in (rule 6).
    """
    try:
        checkout_total.quote_order(
            [checkout_total.from_session_line(line)], currency=domain.DEFAULT_CURRENCY
        )
    except checkout_total.QuoteRefused as refusal:
        return 400, refusal.message
    except services.GatewayUnavailable:
        return 503, domain.UNAVAILABLE_MESSAGE
    return None


def _save_line(request, product, success_text):
    """Check the line, ask the store, keep it. Return the (status, sentence) of the outcome."""
    form = CartLineForm(line_data(request.POST))
    if not form.is_valid():
        return 400, form.first_error()
    # The sheet sends the currency it shows; a money amount is kept in it (rule 6).
    line = form.line_for(product.pk, amount_currency=request.POST.get("currency"))
    slot = _slot(request)
    if cart.get(slot, product.pk) is None and len(cart.lines(slot)) >= cart.MAX_LINES:
        return 409, domain.ERROR_MESSAGES["too_many_lines"]
    refusal = _refusal(line)
    if refusal is not None:
        return refusal
    cart.put(slot, line)
    return 200, success_text.format(name=product.name)


def _answer(request, status, text, target, level=None):
    """Say how a write of the cart ended, the way the client asked for it.

    A script that sent `Accept: application/json` gets JSON and the same status; the cart is read
    only when the write worked, so a refusal costs no query (the database may be what failed). A
    form gets the message in the session and a redirect to `target`, as it always had.
    """
    if wants_json(request):
        if status == 200:
            body = {"ok": True, "mensaje": text, "carrito": bag_payload(request, priced=True)}
        else:
            body = {"ok": False, "error": text}
        return JsonResponse(body, status=status)
    if level == "warning":
        show = messages.warning
    elif status == 200:
        show = messages.success
    else:
        show = messages.error
    show(request, text)
    return redirect(target)


def _over_the_limit(request):
    return throttle.too_many(request, "carrito", CART_WRITES_PER_MINUTE)


def _not_in_the_cart(request, target):
    return _answer(request, 404, "Ese producto ya no estaba en tu carrito.", target, "warning")


def _product_gone(request, target):
    """A product that is not sold (anymore): a 404 page for a form, a 404 in JSON for a script."""
    if not wants_json(request):
        raise Http404
    return _answer(request, 404, domain.ERROR_MESSAGES["product_not_found"], target)


@require_POST
def agregar(request, pk):
    target = _safe_next(request, "ventas:catalogo")
    if _over_the_limit(request):
        return _answer(request, 429, domain.TOO_MANY_REQUESTS_MESSAGE, target)
    product = catalog.active_products().filter(pk=pk).first()
    if product is None:
        return _product_gone(request, target)
    status, text = _save_line(request, product, "{name} se agregó a tu carrito.")
    if status == 200:
        chosen_currency(request, request.POST.get("currency"))
    return _answer(request, status, text, target)


@require_POST
def actualizar(request, pk):
    target = _safe_next(request, "ventas:carrito")
    if _over_the_limit(request):
        return _answer(request, 429, domain.TOO_MANY_REQUESTS_MESSAGE, target)
    if cart.get(_slot(request), pk) is None:
        return _not_in_the_cart(request, target)
    product = catalog.active_products().filter(pk=pk).first()
    if product is None:
        return _product_gone(request, target)
    status, text = _save_line(request, product, "Se actualizó {name}.")
    return _answer(request, status, text, target)


@require_POST
def quitar(request, pk):
    target = _safe_next(request, "ventas:carrito")
    if _over_the_limit(request):
        return _answer(request, 429, domain.TOO_MANY_REQUESTS_MESSAGE, target)
    if not cart.remove(_slot(request), pk):
        return _not_in_the_cart(request, target)
    return _answer(request, 200, "Se quitó el producto de tu carrito.", target)


def _cart_context(request, currency, order_form=None, ask_store=True):
    """What the cart page shows. Its quote is the one call to the database of the page, so it
    spends the budget of the client like a write does (`CART_WRITES_PER_MINUTE`).

    Over the budget, or when the caller says `ask_store=False` (a checkout that was refused
    already), the lines are listed with no quote and the order button blocked: the page answers
    without reaching the database. An empty cart asks nothing and spends nothing.
    """
    lines = public_lines(request)
    over_the_limit = bool(lines) and ask_store and _over_the_limit(request)
    if over_the_limit:
        messages.error(request, domain.TOO_MANY_REQUESTS_MESSAGE)
    if lines and ask_store and not over_the_limit:
        rows, quote, currency, blocked = store_quote_rows(request, lines, currency)
    else:
        rows, quote, blocked = [{"line": line} for line in lines], None, True
    products = {
        product.pk: product
        for product in catalog.active_products().filter(
            pk__in=[line["product_id"] for line in lines]
        )
    }
    for row in rows:
        product = products.get(row["line"]["product_id"])
        row["product"] = product
        row["modes"] = modes_of(product) if product else []
        row["asks_thickness"] = bool(product) and catalog.asks_thickness(product)
        row["warnings"] = [
            domain.WARNING_MESSAGES.get(code, code)
            for code in getattr(row.get("quote"), "warnings", [])
        ]
        if product is None and "error" not in row:
            row["error"] = domain.ERROR_MESSAGES["product_not_found"]
            blocked = True
    return {
        "rows": rows,
        "quote": quote,
        "currency": currency,
        "other_currency": "MXN" if currency == "USD" else "USD",
        "blocked": blocked,
        "order_form": order_form or StoreOrderForm(initial={"currency": currency}),
        "units": domain.UNITS,
        "delivery_labels": domain.DELIVERY_LABELS,
        # The delivery zones offered, nearest first: the card flow asks a delivery for one.
        "zones": [
            zone
            for zone in DeliveryZone.objects.filter(is_active=True).order_by("from_km", "id")
            if shipping.is_usable(zone)
        ],
        "over_the_limit": over_the_limit,
    }


def _cart_page(request, context, status=None, template="ventas/tienda/carrito.html"):
    """Draw the cart page: a 429 when the client is over its budget, `status` if given."""
    if status is None:
        status = 429 if context["over_the_limit"] else 200
    return render(request, template, context, status=status)


SUMMARY_TEMPLATE = "ventas/tienda/resumen.html"


@require_safe
def resumen(request):
    """Step 2 of 2: the lines read-only with the server's quote, the customer's data and the one
    pay button. It files nothing (rule 1); an empty cart goes back to the cart."""
    if not public_lines(request):
        return redirect("ventas:carrito")
    currency = chosen_currency(request, request.GET.get("currency"))
    return _cart_page(request, _cart_context(request, currency), template=SUMMARY_TEMPLATE)


@require_safe
def carrito(request):
    if wants_json(request):
        # The drawer reads the cart (and what the store quotes for it) without leaving the page.
        # An empty cart asks the store nothing, so it spends no write budget (as the HTML page).
        if public_lines(request) and _over_the_limit(request):
            return JsonResponse({"error": domain.TOO_MANY_REQUESTS_MESSAGE}, status=429)
        return JsonResponse(bag_payload(request, priced=True))
    currency = chosen_currency(request, request.GET.get("currency"))
    return _cart_page(request, _cart_context(request, currency))


def _throttled(request):
    """Count this attempt against the IP and the session; True when either is over the limit.

    The cache increments are atomic and the window is fixed when a counter is created, so a
    blocked client cannot keep its window open by insisting.
    """
    keys = [f"checkout-throttle:ip:{client_ip(request)}"]
    if request.session.session_key:
        keys.append(f"checkout-throttle:session:{request.session.session_key}")
    window = settings.CHECKOUT_THROTTLE_WINDOW_SECONDS
    counts = [throttle.count(key, window) for key in keys]
    return any(n > settings.CHECKOUT_THROTTLE_LIMIT for n in counts)


def _open_payment(request, lines, form):
    """Open the card payment of the cart: only a checkout attempt is stored (rule 1).

    Returns the URL of the Stripe session, or None after queuing the reason. No order exists, no
    stock is touched: the signed webhook gives birth to the paid order.
    """
    from ventas.payments import checkout as payments
    from ventas.payments import config

    data = form.cleaned_data
    delivery = data["delivery_type"] == "delivery"
    try:
        config.require_card_payment()
        quote = checkout_total.quote_order(
            [checkout_total.from_session_line(line) for line in lines],
            currency=data["currency"],
            delivery_type=data["delivery_type"],
            zone_id=data.get("zone_id"),
        )
        customer = payments.Customer(
            name=data["customer_name"],
            phone=data["customer_phone"],
            address=data["delivery_address"] if delivery else "",
            notes=f"{STORE_NOTE} {data['notes']}".strip(),
        )
        started = payments.start_checkout(
            quote, customer, channel=STORE_CHANNEL, account=cuenta_de(request)
        )
    except checkout_total.QuoteRefused as refusal:
        messages.error(request, STORE_MESSAGES.get(refusal.code) or refusal.message)
    except config.PaymentsNotConfigured:
        messages.error(request, CARD_UNAVAILABLE)
    except payments.CheckoutFailed:
        messages.error(request, CARD_FAILED)
    except services.GatewayUnavailable:
        messages.error(request, domain.UNAVAILABLE_MESSAGE)
    else:
        request.session[LAST_ATTEMPT_KEY] = str(started.attempt_id)
        return started.url
    return None


@require_POST
def pedido(request):
    """The order form of the cart opens the card payment and sends the customer to Stripe.

    Rule 1: no order is filed here; only the paid webhook gives birth to one. The cart
    stays until the payment is made; the thank-you page clears it once the order exists.
    """
    lines = public_lines(request)
    if not lines:
        messages.error(request, "Tu carrito está vacío: agrega productos antes de pedir.")
        return redirect("ventas:carrito")

    form = StoreOrderForm(request.POST)
    if form.is_valid():
        if _throttled(request):
            messages.error(request, THROTTLED_MESSAGE)
            currency = currency_of(form.cleaned_data["currency"])
            context = _cart_context(request, currency, form, ask_store=False)
            return _cart_page(request, context, status=429, template=SUMMARY_TEMPLATE)
        url = _open_payment(request, lines, form)
        if url is not None:
            return HttpResponseRedirect(url, status=303)

    currency = currency_of(form.data.get("currency"))
    context = _cart_context(request, currency, form)
    return _cart_page(request, context, template=SUMMARY_TEMPLATE)


def _attempt_result(attempt_id):
    """How a card attempt ended, read through `checkout_attempt_result` (the django role cannot
    read `checkout_attempts`): (status, order_id or None)."""
    try:
        result = services.get_gateway().checkout_attempt_result(attempt_id)
    except (services.GatewayError, services.GatewayUnavailable):
        return "unavailable", None
    if not isinstance(result, dict):
        return "unavailable", None
    return result.get("status"), result.get("order_id")


@require_safe
def confirmado(request):
    """The thank-you page: the short id and the total the database stored for the last order.

    It reads only the order this session just placed, never one named in the address, so nobody
    can read another customer's order by guessing it. A card payment names its checkout attempt:
    the order is read through it once the webhook gave birth to it (rule 1). While the payment is
    still open the page says it is being processed (`processing`, no order yet).
    """
    order, status, attempt_id = None, None, None
    try:
        order_id = request.session.get(LAST_ORDER_KEY)
        attempt_id = request.session.get(LAST_ATTEMPT_KEY)
        if attempt_id:
            status, order_id = _attempt_result(attempt_id)
        order = PanelOrder.objects.filter(pk=order_id).first() if order_id else None
    except (ValueError, TypeError, forms.ValidationError):
        # A tampered session id: a UUIDField lookup raises ValidationError for text that is not
        # a UUID, so this branch is reachable.
        order = None
    if order is None and status == "open":
        context = {"order": None, "processing": True}
        return render(request, "ventas/tienda/pedido_confirmado.html", context)
    if order is None:
        return redirect("ventas:catalogo")
    if attempt_id and request.session.get(SPENT_ATTEMPT_KEY) != attempt_id:
        # The payment comes back with a GET (Stripe's `success_url`) and its webhook has no
        # session, so only this page can empty the cart that was just paid. Once per paid
        # attempt: another look at the order, or a request from another site, leaves the cart
        # the customer started afterwards alone. Nothing is charged or filed here.
        cart.clear(_slot(request))
        request.session[SPENT_ATTEMPT_KEY] = attempt_id
    code_row = DeliveryCode.objects.filter(pk=order.pk, used_at__isnull=True).first()
    context = {
        "order": order,
        "processing": False,
        # §6.1: only this session's own order; derived from the nonce, never stored in clear.
        "delivery_code": None
        if code_row is None
        else delivery.code_for(order.pk, bytes(code_row.nonce)),
        "delivery_code_warning": delivery.WARNING,
        "delivery_label": domain.DELIVERY_LABELS.get(order.delivery_type, order.delivery_type),
    }
    return render(request, "ventas/tienda/pedido_confirmado.html", context)


# The live total of the redesigned cart: one call per change, from one client.
TOTALS_PER_MINUTE = 60


def quote_request(request, data):
    """Total the cart a JSON body names (or the session cart when it names none).

    The body is `{"currency", "delivery": {"type", "zone_id"}, "items": [...]}`; see
    `ventas.checkout_total` for the shape of a line. Shared by the total and the payment.
    """
    items = data.get("items")
    if items is None:
        items = [checkout_total.from_session_line(line) for line in public_lines(request)]
    delivery = data.get("delivery") or {}
    if not isinstance(delivery, dict):
        raise checkout_total.QuoteRefused("invalid_delivery_type")
    return checkout_total.quote_order(
        items,
        currency=data.get("currency", domain.DEFAULT_CURRENCY),
        delivery_type=delivery.get("type", "pickup"),
        zone_id=delivery.get("zone_id"),
    )


def refusal_json(refusal, status=400):
    return JsonResponse(
        {"error": refusal.message, "code": refusal.code, "line": refusal.line}, status=status
    )


@require_POST
def total(request):
    """`POST /carrito/total/`: the server-side total of a cart, as JSON (#3439 §5).

    CSRF applies (the script sends `X-CSRFToken`); the limit per client is checked before the
    body is read or the database is asked. It changes nothing: no cart, no order, no stock.
    """
    if throttle.too_many(request, "carrito-total", TOTALS_PER_MINUTE):
        return JsonResponse({"error": domain.TOO_MANY_REQUESTS_MESSAGE}, status=429)
    try:
        quote = quote_request(request, json_body(request, checkout_total.MAX_BODY_BYTES))
    except BodyRefused as refused:
        return JsonResponse({"error": domain.GENERIC_REFUSAL}, status=refused.status)
    except checkout_total.QuoteRefused as refusal:
        return refusal_json(refusal)
    except services.GatewayUnavailable:
        return JsonResponse({"error": domain.UNAVAILABLE_MESSAGE}, status=503)
    return JsonResponse(quote.as_json())
