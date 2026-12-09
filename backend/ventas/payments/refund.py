"""Refund a paid order to the same card (Eduardo's rule 3: only Stripe, never cash, never QR).

One domain function the panel's modal calls (`orders:reembolsar`). Three steps, in this order
(20261128000005_reembolsos.sql):

1. `request_order_refund` reserves the amount in one transaction: only a card charge with its
   payment_intent, never more than what was charged (a double click is refused here, so Stripe is
   asked once), and returns the idempotency key `refund-<refund_id>`.
2. Stripe refunds the payment_intent with that key, after step 1 committed. A replay of the same
   key returns the same refund: Stripe never refunds twice.
3. `record_refund_result` stores what Stripe answered (succeeded or failed; a `pending` refund
   stays `requested`). When the succeeded refunds of the charge add up to it (one full refund or
   several partials), the order is cancelled, which returns its stock (`set_order_status`).
"""

import logging
from dataclasses import dataclass

from ventas import services
from ventas.models import OrderPayment, OrderRefund, PanelOrder
from ventas.payments import config
from ventas.payments import gateway as provider_port

logger = logging.getLogger("ventas.payments")


OPEN_STATUSES = ("confirmed", "preparing", "ready", "out_for_delivery")


class RefundFailed(Exception):
    """Stripe refused or could not be reached; the refund is recorded failed."""


@dataclass(frozen=True)
class Refunded:
    refund_id: int
    amount_minor: int
    full: bool
    pending: bool = False
    cancelled: bool = False


def refund_order(order_id, reason: str, staff_ref: str, amount_minor: int | None = None):
    """Refund `amount_minor` (the whole charge when None). Raises `services.GatewayError` for a
    rule of the store, `RefundFailed` for the provider, `config.PaymentsNotConfigured`."""
    gateway = services.get_gateway()
    payment = OrderPayment.objects.filter(order_id=order_id).first()
    if payment is None:
        raise services.GatewayError("no_card_payment")
    amount = payment.amount_minor if amount_minor is None else amount_minor
    provider = provider_port.get_provider()
    asked = gateway.request_order_refund(order_id, amount, reason, staff_ref)
    try:
        answer = provider.refund(
            asked["payment_intent_id"],
            asked["idempotency_key"],
            asked["amount_minor"],
            refund_id=asked["refund_id"],
        )
    except (provider_port.PaymentProviderError, config.PaymentsNotConfigured) as error:
        code = getattr(error, "code", None) or "provider_error"
        gateway.record_refund_result(asked["refund_id"], None, "failed", code)
        logger.error("Refund %s of order %s failed at the provider", asked["refund_id"], order_id)
        raise RefundFailed(asked["refund_id"]) from None
    answer = answer if isinstance(answer, dict) else {}
    status = answer.get("status")
    if status == "pending":
        # Stripe has not finished: the refund stays `requested` (it still counts against the
        # charge) and nothing is cancelled yet. Its final state is recorded when Stripe settles it.
        logger.info("Refund %s of order %s is pending at Stripe", asked["refund_id"], order_id)
        return Refunded(asked["refund_id"], asked["amount_minor"], full=False, pending=True)
    status = "succeeded" if status == "succeeded" else "failed"
    gateway.record_refund_result(asked["refund_id"], answer.get("id"), status, None)
    if status != "succeeded":
        raise RefundFailed(asked["refund_id"])
    full = cancel_if_covered(gateway, order_id, staff_ref)
    cancelled = PanelOrder.objects.filter(pk=order_id, status="cancelled").exists()
    return Refunded(asked["refund_id"], asked["amount_minor"], full, cancelled=cancelled)


def cancel_if_covered(gateway, order_id, actor) -> bool:
    """Cancel the order when every succeeded refund of its charge adds up to it (one full refund
    or several partials); `set_order_status` returns its stock. True when covered."""
    payment = OrderPayment.objects.filter(order_id=order_id).first()
    if payment is None:
        return False
    refunded = sum(
        OrderRefund.objects.filter(payment_id=payment.pk, status="succeeded").values_list(
            "amount_minor", flat=True
        )
    )
    if refunded < payment.amount_minor:
        return False
    # An open order is cancelled (its stock comes back). A delivered one cannot be: the money
    # still goes back to the card and the order stays delivered (the meat already left).
    if PanelOrder.objects.filter(pk=order_id, status__in=OPEN_STATUSES).exists():
        gateway.set_order_status(order_id, "cancelled", actor)
    return True
