"""Loyalty points of a delivered order (20261128000010 `award_order_points`).

Called once an order becomes delivered (the code at the counter, or the board's move). The door
decides everything (program on, account, minimum, once per order); calling it twice is safe. A
failure never undoes the delivery: it is logged and the points can be awarded again later.
"""

import logging

from ventas import services

logger = logging.getLogger("ventas.loyalty")


def award(order_id, staff_ref, gateway=None):
    gateway = gateway or services.get_gateway()
    try:
        result = gateway.award_order_points(order_id, staff_ref or "panel")
    except (services.GatewayError, services.GatewayUnavailable):
        logger.exception("Points of order %s were not awarded; try again later", order_id)
        return None
    return result
