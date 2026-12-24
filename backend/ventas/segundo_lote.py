"""«Monitoreo del segundo lote»: the paid orders that wait for stock (T10, Eduardo 2026-12-10).

Rule 2: a paid order the stock fell short of is never refused; it is born paid with the second-lot
mark (`PanelOrder.second_batch`, set by `complete_checkout_attempt`) and one row per missing
product in `shortfalls`. Eduardo: those orders wait in a block; when the stock is updated, the
customers move to the kanban by themselves.

This module is that rule, computed when the page is drawn and nothing else: it reads, never writes
to `public`, and never changes a status. Moving an order to «En preparación» stays manual, because
that click records which collaborator took it.

"Covered" is decided with `inventory.sources.draw_stock`, the function the store's sales use to
split a sale between a product's own stock and its source, so availability is never re-implemented
here. Orders are taken oldest first against the stock that is left, so two orders cannot both
claim the last kilo.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.utils import timezone
from django.utils.timesince import timesince

from inventory.models import Product
from inventory.sources import InventoryError, draw_stock
from ventas.models import PanelOrder, initials_of

# "confirmed" is the status the webhook gives a paid order; "paid" is the name the plan reserves.
WAITING_STATUSES = ("confirmed", "paid")
ZERO = Decimal("0")


@dataclass(frozen=True)
class Missing:
    product_id: int | None
    text: str


@dataclass(frozen=True)
class Waiting:
    """One order that waits: who, what is missing and for how long."""

    order: PanelOrder
    customer: str
    missing: list[Missing]
    waited: str

    @property
    def initials(self) -> str:
        return initials_of(self.customer)


@dataclass
class Monitor:
    waiting: list[Waiting] = field(default_factory=list)

    @property
    def waiting_ids(self) -> set:
        return {row.order.pk for row in self.waiting}


def _quantity(value) -> Decimal | None:
    try:
        quantity = Decimal(str(value))
    except InvalidOperation:
        return None
    return quantity if quantity.is_finite() and quantity > 0 else None


def missing_text(quantity: Decimal, unit: str, name: str) -> str:
    """«0.75 kg de Arrachera», «2 pzas de Camiseta»: what is owed, in the product's own unit."""
    amount = format(quantity.normalize(), "f")
    if unit == "piece":
        return f"{amount} {'pza' if quantity == 1 else 'pzas'} de {name}"
    return f"{amount} kg de {name}"


def _available(product: Product, now: datetime) -> bool:
    """A product marked «sin stock hasta nuevo aviso», or not yet back, cannot fill an order."""
    if product.availability == "out_until_notice":
        return False
    return not (
        product.availability == "available_from"
        and (product.available_from is None or product.available_from > now)
    )


class _Stock:
    """What is on hand while the orders are taken oldest first: each claim lowers what is left."""

    def __init__(self, products: dict[int, Product]):
        self.products = products
        self.own = {pk: product.stock for pk, product in products.items()}

    def source_of(self, product: Product) -> Product | None:
        return self.products.get(product.source_product_id) if product.source_product_id else None

    def try_claim(self, needs: list[tuple[Product, Decimal]]) -> bool:
        """Claim every need of one order, or none of them. True when all were covered."""
        own = dict(self.own)
        for product, need in needs:
            source = self.source_of(product)
            if source is None and not product.track_stock:
                continue  # a product that tracks nothing never falls short
            have = own[product.pk] if product.track_stock else ZERO
            try:
                draw = draw_stock(
                    need,
                    own_kg=have,
                    source_kg=None if source is None else own[source.pk],
                )
            except InventoryError:
                return False
            if product.track_stock:
                own[product.pk] -= draw.from_own
            if source is not None:
                own[source.pk] -= draw.from_source
        self.own = own
        return True


def monitor(now: datetime | None = None) -> Monitor:
    """The orders that wait for stock right now, oldest first."""
    now = now or timezone.now()
    candidates = list(
        PanelOrder.objects.filter(second_batch=True, status__in=WAITING_STATUSES).order_by(
            "created_at"
        )
    )
    if not candidates:
        return Monitor()
    ids = {
        row.get("product_id")
        for order in candidates
        for row in order.shortfalls or []
        if isinstance(row, dict) and isinstance(row.get("product_id"), int)
    }
    products = {product.pk: product for product in Product.objects.filter(pk__in=ids)}
    sources = {
        product.source_product_id for product in products.values() if product.source_product_id
    } - set(products)
    products.update({product.pk: product for product in Product.objects.filter(pk__in=sources)})
    stock = _Stock(products)

    waiting = []
    for order in candidates:
        needs, missing, blocked = [], [], False
        for row in order.shortfalls or []:
            if not isinstance(row, dict):
                continue
            quantity = _quantity(row.get("short_qty"))
            if quantity is None:
                continue
            product = products.get(row.get("product_id"))
            name = row.get("product_name") or (product.name if product else "producto")
            unit = product.stock_unit if product else "kg"
            missing.append(Missing(row.get("product_id"), missing_text(quantity, unit, name)))
            if product is None or not _available(product, now):
                blocked = True
            else:
                needs.append((product, quantity))
        if blocked or not stock.try_claim(needs):
            waiting.append(
                Waiting(
                    order=order,
                    customer=order.customer_name or "Sin nombre",
                    missing=missing,
                    waited=timesince(order.created_at, now, depth=1),
                )
            )
    return Monitor(waiting=waiting)
