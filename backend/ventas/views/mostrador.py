"""The sale at the counter of the panel (/panel/ventas/): list, cart, process, order detail.

The views list the products, add them to a cart and process the order. Those three steps work
on the real catalogue: every number comes from the Postgres functions of the store
(`ventas.services`), the cart in the session holds only what the staff asked for, and the store
creates the order in the database. Once the store accepts it, Django keeps a copy of the sale,
its ticket and its order, through `order_manager.services.record_counter_order`.

Every panel route is wrapped in `panel_admin_required` first and then in the check of its HTTP
method, so a visitor without a panel session is sent to the access bridge whatever the method.
"""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST, require_safe

from clientes.models import Cliente
from order_manager.services import record_counter_order
from panel.access import PANEL_SESSION_KEY, panel_admin_required
from ventas import cart, catalog, checkout_total, domain, services
from ventas.forms import CartLineForm, OrderForm
from ventas.models import PanelOrder
from ventas.views.comun import (
    currency_of,
    listing,
    modes_of,
    store_quote_rows,
    with_contents,
    with_labels,
)

SALE_PER_PAGE = 30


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
    line = form.line_for(product.pk)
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
    if form.is_valid():
        try:
            order_id = services.get_gateway().create_order_staff(
                items=lines,
                staff_ref=request.session.get(PANEL_SESSION_KEY),
                **form.order_values(),
            )
        except services.GatewayError as error:
            messages.error(request, domain.message_for(error.code))
        except services.GatewayUnavailable:
            messages.error(request, domain.UNAVAILABLE_MESSAGE)
        else:
            cart.clear(request.session)
            cart.drop_customer(request.session)
            # The sale is done. The empty cart is saved now and not with the answer: if something
            # cuts the request short from here on, it does not come back full to be charged again.
            request.session.save()
            record_counter_order(cashier=request.user, order_id=order_id)
            messages.success(request, "Pedido registrado.")
            return redirect("ventas:pedido_detalle", pk=order_id)

    currency = currency_of(form.data.get("currency"))
    return render(request, "ventas/ventas.html", _sale_context(request, currency, form))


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
    address = order.delivery_address if isinstance(order.delivery_address, dict) else {}
    context = {
        "order": order,
        "status_label": domain.status_label(order.status, order.delivery_type),
        "channel_label": domain.CHANNEL_LABELS.get(order.channel, order.channel),
        "payment_label": domain.PAYMENT_LABELS.get(order.payment_method or "", "Sin indicar"),
        "delivery_label": domain.DELIVERY_LABELS.get(order.delivery_type, order.delivery_type),
        "address": address.get("address", ""),
    }
    return render(request, "ventas/pedido_detalle.html", context)
