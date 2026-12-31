"""Moving a paid order on: the one road, whoever walks it.

The board of the panel and the one of who works in the store both come here, so an order that
advances leaves the same trace from either: who prepares it, who takes it to its door and the
points it earns. The status itself is written only by the database (`set_order_status`).
"""

import logging
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from cuentas.models import Trabajador
from ventas import puntos_telefono, services
from ventas.domain import ERROR_MESSAGES
from ventas.models import (
    OrderAssignment,
    OrderRefund,
    claim_order,
    finish_order,
    finish_route,
    release_order,
    release_route,
    take_route,
)

logger = logging.getLogger(__name__)

REFUND_UNDER_WAY = ERROR_MESSAGES["refund_under_way"]


def refunds_under_way():
    """The orders whose money is going back to the customer: the meat does not leave meanwhile."""
    return OrderRefund.objects.filter(status="requested").values("order_id")


def refund_under_way(order_id) -> bool:
    return refunds_under_way().filter(order_id=order_id).exists()


def kilos_of(order) -> Decimal:
    return sum((Decimal(line.get("quantity_kg") or 0) for line in order.lines), Decimal(0))


def advance(order_id, status, *, staff, name="", order=None) -> None:
    """Ask the store for the move and keep the books that hang from it.

    A move the store refuses raises what the gateway raises, and nothing else is written.
    """
    services.get_gateway().set_order_status(order_id, status, staff)
    settle(order_id, status, staff=staff, name=name, order=order)


def settle(order_id, status, *, staff, name="", order=None) -> None:
    """The books of a move the store already made: who had the order, its trip and its points.

    Two moves reach the store through another door and end here too: the delivery against a code
    (`delivery.redeem`) and the cancel of a refund. Doing it twice changes nothing.
    """
    _keep_books(order_id, status, order, staff, name)
    puntos_telefono.settle_phone_points(order_id, status, staff_ref=staff)
    if status == "delivered":
        from ventas import loyalty

        loyalty.award(order_id, staff)


def _keep_books(order_id, status, order, staff, name) -> None:
    """Record who has the order, after the store accepted the move (T5 contract).

    "En preparación" claims it for `staff`, "En camino" gives it to who delivers, "Listo" or
    "Entregado" finishes it, and a move back to before preparation or a cancel releases it. A
    failure here is logged and never hides or undoes the move, which is already done in the store.
    """
    try:
        with transaction.atomic():
            if status == "preparing":
                if staff and order is not None:
                    claim_order(
                        order_id,
                        staff,
                        staff_name=name,
                        lines_count=len(order.lines),
                        kilos=kilos_of(order),
                    )
                    # Taken or chosen beforehand: the dispatch counts from this move.
                    if order.status == "confirmed":
                        OrderAssignment.objects.filter(
                            order_id=order_id, finished_at__isnull=True
                        ).update(started_at=timezone.now())
            elif status == "out_for_delivery":
                _give_route(order_id)
            elif status in ("ready", "delivered"):
                finish_order(order_id)
                if status == "delivered":
                    finish_route(order_id)
            elif status in ("cancelled", "pending", "confirmed"):
                release_order(order_id)
                release_route(order_id)
    except Exception:
        logger.exception("Could not record who has order %s (move to %s)", order_id, status)


def _give_route(order_id) -> None:
    """An order the panel sends out goes to who delivers today, when it is only one person.

    Whoever leaves with it from their own board already has the route, and keeps it.
    """
    couriers = Trabajador.objects.filter(is_active=True, delivers=True)[:2]
    if len(couriers) == 1:
        take_route(order_id, str(couriers[0].account_id), staff_name=couriers[0].name)
