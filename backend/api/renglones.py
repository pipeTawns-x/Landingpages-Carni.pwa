"""The lines of one purchase.

A counter sale is read from the ticket the register kept (order, cart, items and products), and the
money of each line from what the store charged: it is never worked out again here.
"""

from decimal import Decimal, InvalidOperation

from django.urls import reverse

from cart.models import SaleMode
from inventory.models import Product
from order_manager.models import Order


def en_venta(ids):
    """Which of these products the store sells now."""
    sold = Product.objects.filter(pk__in=ids, is_active=True, category__is_active=True)
    return set(sold.values_list("pk", flat=True))


def enlace(product, sold):
    """The id and the address of a product, or neither when it is no longer sold."""
    if product in sold:
        return {"producto": product, "url": reverse("ventas:producto", args=[product])}
    return {"producto": None, "url": ""}


def medida(line):
    """How much a line brings: `(amount, unit)`, by the piece or by the kilo."""
    pieces = line.get("pieces") or (1 if line.get("components") else None)
    try:
        if pieces:
            return Decimal(str(pieces)), "pieza"
        return Decimal(str(line.get("quantity_kg"))), "kg"
    except InvalidOperation:
        return Decimal("0"), "kg"


def cantidad(amount, unit):
    """The amount and its unit as the screen writes them: "4.5" kg, "1" pieza, "3" piezas."""
    if unit == "pieza" and amount != 1:
        unit = "piezas"
    return {"cantidad": format(amount.normalize(), "f"), "unidad": unit}


def _money(value):
    try:
        return f"{Decimal(str(value)):.2f}"
    except InvalidOperation:
        return "0.00"


def _sold(order):
    """`(product id, name, amount, unit, money)` of each line, as the store recorded it."""
    return [
        (row.get("product_id"), (row.get("product_name") or "").strip(), *medida(row))
        + (row.get("subtotal"),)
        for row in order.lines or []
    ]


def _from_ticket(order):
    """The same from the ticket of a counter sale, or None when it has none."""
    ticket = (
        Order.objects.filter(supabase_order_id=order.pk)
        .select_related("cart")
        .prefetch_related("cart__cartitem_set__product")
        .first()
    )
    if ticket is None:
        return None
    charged = {}
    for row in order.lines or []:
        charged.setdefault(row.get("product_id"), Decimal("0"))
        charged[row.get("product_id")] += Decimal(_money(row.get("subtotal")))
    return [
        (
            item.product_id,
            item.product.name,
            item.quantity,
            "pieza" if item.sale_mode == SaleMode.PIECES else "kg",
            charged.get(item.product_id),
        )
        for item in ticket.cart.cartitem_set.all()
    ]


def renglones(order) -> list:
    lines = _from_ticket(order) if order.channel == "mostrador" else None
    lines = _sold(order) if lines is None else lines
    sold = en_venta([product for product, *_ in lines if product])
    return [
        enlace(product, sold) | {"nombre": name, "importe": _money(cost)} | cantidad(amount, unit)
        for product, name, amount, unit, cost in lines
    ]
