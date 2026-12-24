"""Context every template receives from `ventas`."""

from django.urls import reverse
from django.utils.functional import SimpleLazyObject

from inventory.models import Category
from ventas import catalog, checkout_total, domain, services
from ventas import negocio as business
from ventas.cart import public_lines


def negocio(request):
    """The business data for the header and the footer of the public pages."""
    return {
        "negocio": SimpleLazyObject(lambda: business.current()[0]),
        "horario": SimpleLazyObject(lambda: business.current()[1]),
    }


def _amount_of(line, product):
    """How the customer asked for a line, in words: "0.5 kg", "$150", "4 piezas · 1.25 in",
    "2 paquetes"."""
    amount, mode = line["amount"], line["mode"]
    if mode == "money":
        return f"${amount}"
    if mode == "weight":
        return f"{amount} {line['unit'] or 'kg'}"
    word = "paquete" if product.unit_label == "paquete" else "pieza"
    pieces = word if amount == "1" else f"{word}s"
    thickness = f" · {line['thickness_in']} in" if line.get("thickness_in") else ""
    return f"{amount} {pieces}{thickness}"


def _bag(request):
    """The lines of the public cart with the name of each product, for the cart panel.

    No price: the page paints without asking the store. The drawer asks for the prices when it
    opens (`bag_payload`). A product that left the catalogue drops out of the panel (the cart page
    explains it when the order is placed). `line` is the line as it was kept, for the editor.
    """
    lines = public_lines(request.session)
    if not lines:
        return []
    products = catalog.active_products().in_bulk([line["product_id"] for line in lines])
    return [
        {
            "product": products[line["product_id"]],
            "amount": _amount_of(line, products[line["product_id"]]),
            "note": line["note"],
            "line": line,
        }
        for line in lines
        if line["product_id"] in products
    ]


def _priced(request):
    """The pickup quote of the whole cart, in pesos: (line totals by product, total).

    It uses the same `checkout_total.quote_order` as the cart page and the charge, but in the
    default currency and without delivery: the currency and the delivery zone are chosen on the
    cart page, so the charge can differ from this number. That is why the drawer labels it a
    subtotal and warns that delivery is added later. If the store refuses a line or cannot be
    reached, there are no prices (`None`): the drawer then says the store calculates them.
    """
    lines = public_lines(request.session)
    if not lines:
        return None
    try:
        quote = checkout_total.quote_order(
            [checkout_total.from_session_line(line) for line in lines],
            currency=domain.DEFAULT_CURRENCY,
        )
    except (checkout_total.QuoteRefused, services.GatewayUnavailable):
        return None
    totals = {line.product_id: f"{line.total:.2f}" for line in quote.lines}
    return totals, f"{quote.total_mxn:.2f}"


def bag_payload(request, priced=False):
    """The cart panel as JSON: the same lines as `bolsa`, and with `priced` what the store quotes.

    A script that adds, edits or removes a line draws the drawer from this, so what it shows is
    what the next page would print. With `priced` each line carries `precio` and the cart `total`
    (pesos, as text) from the one quote of the server; nothing here is read from the browser.
    """
    lines = _bag(request)
    quote = _priced(request) if priced and lines else None
    totals, total = quote if quote else ({}, None)
    return {
        "total_lineas": len(lines),
        "total": total,
        "lineas": [
            {
                "producto_id": line["product"].pk,
                "nombre": line["product"].name,
                "url": reverse("ventas:producto", args=[line["product"].pk]),
                "imagen": line["product"].image_src,
                "cantidad": line["amount"],
                "nota": line["note"],
                "precio": totals.get(line["product"].pk),
                "modo": line["line"]["mode"],
                "monto": line["line"]["amount"],
                "unidad": line["line"]["unit"],
                "grosor": line["line"].get("thickness_in") or None,
                "modos": [
                    {"valor": mode, "etiqueta": domain.MODE_LABELS[mode]}
                    for mode in catalog.sale_modes(line["product"])
                ],
                "actualizar": reverse("ventas:tienda_actualizar", args=[line["product"].pk]),
                "quitar": reverse("ventas:tienda_quitar", args=[line["product"].pk]),
            }
            for line in lines
        ],
    }


def tienda(request):
    """The cart panel and the categories of the menu, read only when a template uses them."""
    return {
        "bolsa": SimpleLazyObject(lambda: _bag(request)),
        "menu_categorias": SimpleLazyObject(
            lambda: list(Category.objects.filter(is_active=True).order_by("order", "name"))
        ),
    }
