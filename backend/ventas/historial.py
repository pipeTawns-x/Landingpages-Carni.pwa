"""The history of Pedidos and the money of a ticket.

The history lists every paid order, from the newest to the first, twenty by page. Two GET
parameters filter it on the server, `historial` (`recientes` or `entregados`) and `entrega`
(`todos`, `domicilio` or `recoger`), and `pagina` turns it. A value that is not on the list reads as
the default, so a hand-edited URL never breaks the page.
The ticket money is derived from the order the panel already reads: the lines add up to the
subtotal and what the order total holds beyond them is the shipping fee. Everything is `Decimal`.
"""

from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from django.core.paginator import Paginator

from ventas.models import PanelOrder

PAGE_SIZE = 20
PAID_STATUSES = ("confirmed", "preparing", "ready", "out_for_delivery", "delivered")

VIEWS = {"recientes": "Todos", "entregados": "Entregados"}
KINDS = {"todos": "Todo", "domicilio": "Domicilio", "recoger": "Recoger en tienda"}
KIND_TO_DELIVERY = {"domicilio": "delivery", "recoger": "pickup"}
DEFAULT_VIEW = "recientes"
DEFAULT_KIND = "todos"


def choose(value, allowed, default):
    """`value` when it is one of `allowed`, otherwise `default`."""
    return value if value in allowed else default


def _url(**params):
    return f"?{urlencode(params)}#historial"


def history(query):
    """The history for the GET parameters in `query`: one page and the links around it."""
    from ventas.views.comun import with_labels  # lazy: the views import this module

    view = choose(query.get("historial"), VIEWS, DEFAULT_VIEW)
    kind = choose(query.get("entrega"), KINDS, DEFAULT_KIND)
    orders = PanelOrder.objects.filter(status__in=PAID_STATUSES)
    if view == "entregados":
        orders = orders.filter(status="delivered")
    if kind in KIND_TO_DELIVERY:
        orders = orders.filter(delivery_type=KIND_TO_DELIVERY[kind])
    page = Paginator(orders.order_by("-created_at", "pk"), PAGE_SIZE).get_page(query.get("pagina"))
    chosen = {"historial": view, "entrega": kind}
    return {
        "rows": [with_labels(order) for order in page],
        "page": page,
        "newer": _url(**chosen, pagina=page.number - 1) if page.has_previous() else "",
        "older": _url(**chosen, pagina=page.number + 1) if page.has_next() else "",
        "view": view,
        "kind": kind,
        "views": [
            {"label": label, "url": _url(historial=key, entrega=kind), "active": key == view}
            for key, label in VIEWS.items()
        ],
        "kinds": [
            {"label": label, "url": _url(historial=view, entrega=key), "active": key == kind}
            for key, label in KINDS.items()
        ],
    }


def _money(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def amounts(order):
    """Subtotal, shipping and total of an order, as `Decimal`.

    The panel keeps no shipping column: the fee is what the total holds beyond the lines. A pickup
    order, or one whose lines already add up to the total, has no fee.
    """
    total = _money(order.total_mxn)
    if not order.lines:
        return {"subtotal": total, "shipping": Decimal("0"), "total": total}
    subtotal = sum((_money(line.get("subtotal")) for line in order.lines), Decimal("0"))
    shipping = total - subtotal if order.delivery_type == "delivery" else Decimal("0")
    if shipping < 0:
        shipping = Decimal("0")
    return {"subtotal": subtotal, "shipping": shipping, "total": total}


def address_of(order):
    """The delivery address text of an order, or an empty string (a pickup order has none).

    The counter writes it under "address" (ventas/forms.py) and the online store under "text"
    (ventas/payments/checkout.py).
    """
    address = order.delivery_address if isinstance(order.delivery_address, dict) else {}
    return str(address.get("address") or address.get("text") or "")
