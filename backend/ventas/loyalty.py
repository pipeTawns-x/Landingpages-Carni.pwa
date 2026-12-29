"""Loyalty points of a delivered order, and taking them back when all its money is returned.

`award` runs once an order becomes delivered (the code at the counter, or the board's move). The
door decides everything (program on, account, minimum, once per order); calling it twice is safe.
`take_back` runs once a refund covers the whole charge. A failure never undoes the delivery or the
refund: it is logged.
"""

import logging

from django.db import DatabaseError, connection, transaction

from cuentas.nivel import mostrador_en_la_semana
from ventas import services
from ventas.models import LoyaltyCustomer, LoyaltyMovement, OrderAccount, PanelOrder

logger = logging.getLogger("ventas.loyalty")

# The ledger has no order column for an adjustment: its note says which order, once.
TAKE_BACK = "Devolución del pedido {}"


def _counter_week(order_id):
    """What the account of this order bought at the counter in the week of the order."""
    accounts = OrderAccount.objects.filter(order_id=order_id)
    account = accounts.values_list("account_id", flat=True).first()
    order = PanelOrder.objects.filter(pk=order_id)
    created_at = order.values_list("created_at", flat=True).first()
    return mostrador_en_la_semana(account, at=created_at)


def award(order_id, staff_ref, gateway=None):
    gateway = gateway or services.get_gateway()
    try:
        counter = _counter_week(order_id)
        result = gateway.award_order_points(order_id, staff_ref or "panel", counter)
    except (services.GatewayError, services.GatewayUnavailable):
        logger.exception("Points of order %s were not awarded; try again later", order_id)
        return None
    return result


def take_back(order_id, staff_ref, gateway=None) -> int | None:
    """Take off the account the points `order_id` earned, never below zero.

    Answers how many of them the account had already spent, so could not be taken; None when the
    database refused and all of them are still there.
    """
    note = TAKE_BACK.format(order_id)
    try:
        # Its own savepoint: in Postgres a refused call would abort the transaction around it.
        with transaction.atomic():
            if connection.vendor == "postgresql":
                # Two refunds that finish at once wait here, so the second one sees the note.
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [note])
            earned = LoyaltyMovement.objects.filter(order_id=order_id, reason="earn").first()
            if earned is None:
                return 0
            account = earned.user_id
            if LoyaltyMovement.objects.filter(user_id=account, note__startswith=note).exists():
                return 0
            customer = LoyaltyCustomer.objects.filter(pk=account).first()
            points = min(earned.points, customer.points if customer else 0)
            spent = earned.points - points
            if spent:
                logger.warning("Order %s: %s of its points were already spent", order_id, spent)
                note = f"{note} ({spent} ya gastados)"
            if points:
                gateway = gateway or services.get_gateway()
                gateway.adjust_loyalty_points(account, -points, note, staff_ref or "panel")
            return spent
    except (services.GatewayError, services.GatewayUnavailable, DatabaseError):
        logger.exception("Points of the refunded order %s were not taken back", order_id)
        return None
