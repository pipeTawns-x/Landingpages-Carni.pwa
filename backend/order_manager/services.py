"""Django's record of a counter sale: its ticket and its order.

The sale is already registered in the store (`ventas.models.PanelOrder`, the Supabase view). The
counter view calls `record_counter_order` right after that, so nothing here may turn a finished
sale into an error page: any failure is logged and answered with `None`. Django does not save the
session of an error page, so the cart would come back full and the sale could be charged twice.
"""

import logging
import uuid
from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction

from cart.models import Cart, CartItem, SaleMode
from order_manager.models import Order
from ventas.models import PanelOrder

logger = logging.getLogger(__name__)

KILO_STEP = Decimal("0.001")
# `CartItem.quantity` is Decimal(10, 3): seven digits before the point.
MAX_QUANTITY = Decimal("9999999.999")


def _stored(order_id: uuid.UUID) -> Order | None:
    return Order.objects.filter(supabase_order_id=order_id).first()


def _quantity(line: dict) -> Decimal | None:
    """The pieces for a sale by pieces, otherwise the kilos; `None` when it is not usable."""
    try:
        if line.get("sale_mode") == SaleMode.PIECES:
            pieces = line.get("pieces")
            if isinstance(pieces, bool) or not isinstance(pieces, int):
                return None
            quantity = Decimal(pieces)
        else:
            quantity = Decimal(str(line.get("quantity_kg"))).quantize(KILO_STEP)
    except (InvalidOperation, ValueError):
        return None
    if not quantity.is_finite() or not KILO_STEP <= quantity <= MAX_QUANTITY:
        return None
    return quantity


def _usable_lines(lines) -> dict[int, tuple[Decimal, str]]:
    """Map each product to its quantity and sale mode; log, by number, what cannot be kept."""
    kept: dict[int, tuple[Decimal, str]] = {}
    for number, line in enumerate(lines if isinstance(lines, list) else [], start=1):
        line = line if isinstance(line, dict) else {}
        product_id = line.get("product_id")
        quantity = _quantity(line)
        if isinstance(product_id, bool) or not isinstance(product_id, int) or quantity is None:
            logger.warning("line %s skipped: no integer product or no positive quantity", number)
            continue
        mode = line.get("sale_mode")
        if mode not in SaleMode.values:
            logger.warning("line %s skipped: unknown sale mode", number)
            continue
        if product_id in kept:
            # A ticket has one line per product: the same cut twice adds up, in the same mode.
            total, first_mode = kept[product_id]
            if mode != first_mode:
                logger.warning("line %s skipped: the product repeats in another sale mode", number)
                continue
            quantity += total
        kept[product_id] = (quantity, mode)
    return kept


def _create(cashier, panel_order: PanelOrder) -> Order:
    cart = Cart.objects.create(user=cashier)
    CartItem.objects.bulk_create(
        CartItem(cart=cart, product_id=product_id, quantity=quantity, sale_mode=mode)
        for product_id, (quantity, mode) in _usable_lines(panel_order.lines).items()
    )
    return Order.objects.create(
        cart=cart, total=panel_order.total_mxn, supabase_order_id=panel_order.order_id
    )


def record_counter_order(*, cashier, order_id: uuid.UUID) -> Order | None:
    """Keep the ticket and the order of a stored sale; the second call returns the first's order."""
    try:
        if (order := _stored(order_id)) is not None:
            return order
        panel_order = PanelOrder.objects.filter(pk=order_id).first()
        if panel_order is None:
            logger.warning("the order to record is not in the store")
            return None
        try:
            with transaction.atomic():
                return _create(cashier, panel_order)
        except IntegrityError:
            # Another call claimed the same order first: the unique constraint decided.
            if (order := _stored(order_id)) is None:
                raise
            return order
    except Exception:
        logger.exception("the sale is in the store but its ticket and order were not recorded")
        return None
