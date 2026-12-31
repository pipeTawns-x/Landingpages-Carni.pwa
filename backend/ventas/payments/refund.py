"""Refund a paid order to the same card (Eduardo's rule 3: only Stripe, never cash, never QR).

One domain function the panel's modal calls (`orders:reembolsar`). Three steps, in this order
(20261128000005_reembolsos.sql):

1. `request_order_refund` reserves the amount in one transaction: only a card charge with its
   payment_intent, never more than what was charged (a double click is refused here, so Stripe is
   asked once), and returns the idempotency key `refund-<refund_id>`.
2. Stripe refunds the payment_intent with that key, after step 1 committed. A replay of the same
   key returns the same refund: Stripe never refunds twice.
3. `record_refund_result` stores what Stripe answered (succeeded or failed; a `pending` refund
   stays `requested`). Only a definite refusal is failed: a lost answer is asked again once with
   the same key, and if it is still unknown the refund stays `requested` for the webhook. When the
   succeeded refunds of the charge add up to it (one full refund or several partials), the order is
   cancelled, which returns its stock (`set_order_status`), and the points it earned leave the
   account (`loyalty.take_back`). Only whoever records the result takes them.
"""

import logging
from dataclasses import dataclass

from django.db import transaction

from ventas import avance, domain, loyalty, services
from ventas.models import OrderPayment, OrderRefund, PanelOrder
from ventas.payments import config
from ventas.payments import gateway as provider_port

logger = logging.getLogger("ventas.payments")


# What Stripe says when a refund is over; any other word means that it is not over yet.
FINAL = {"succeeded": "succeeded", "failed": "failed", "canceled": "failed"}


class RefundFailed(Exception):
    """Stripe refused the refund; it is recorded failed."""


@dataclass(frozen=True)
class Refunded:
    refund_id: int
    amount_minor: int
    full: bool
    pending: bool = False
    cancelled: bool = False
    points_spent: int | None = 0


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
        answer = _ask(provider, asked)
    except (provider_port.PaymentProviderError, config.PaymentsNotConfigured) as error:
        code = getattr(error, "code", None) or "provider_error"
        gateway.record_refund_result(asked["refund_id"], None, "failed", code)
        logger.error("Refund %s of order %s failed at the provider", asked["refund_id"], order_id)
        raise RefundFailed(asked["refund_id"]) from None
    answer = answer if isinstance(answer, dict) else {}
    status = FINAL.get(answer.get("status"))
    if status is None:
        # Stripe has not finished, or its answer says nothing final: the refund stays `requested`
        # (it still counts against the charge) and nothing is cancelled yet. Its final state is
        # recorded when Stripe settles it.
        logger.info("Refund %s of order %s is pending at Stripe", asked["refund_id"], order_id)
        return Refunded(asked["refund_id"], asked["amount_minor"], full=False, pending=True)
    recorded = gateway.record_refund_result(asked["refund_id"], answer.get("id"), status, None)
    if status != "succeeded":
        raise RefundFailed(asked["refund_id"])
    full = cancel_if_covered(gateway, order_id, staff_ref)
    # The webhook may have recorded it first: then the points are already its business.
    spent = 0
    if full and recorded == "recorded":
        spent = loyalty.take_back(order_id, staff_ref, gateway)
    cancelled = _is_cancelled(order_id)
    return Refunded(
        asked["refund_id"], asked["amount_minor"], full, cancelled=cancelled, points_spent=spent
    )


def _ask(provider, asked):
    """Stripe's answer. An unknown result (no answer, a 5xx, the key still in use) is asked once
    more with the SAME idempotency key, so Stripe never refunds twice; if it is still unknown it is
    `pending` and the webhook settles it. A definite refusal, or a request that never left for lack
    of connection, is raised."""

    def send():
        return provider.refund(
            asked["payment_intent_id"],
            asked["idempotency_key"],
            asked["amount_minor"],
            refund_id=asked["refund_id"],
        )

    try:
        return send()
    except provider_port.PaymentProviderError as error:
        if error.never_sent or _refused(error):
            raise
    try:
        return send()
    except provider_port.PaymentProviderError as error:
        # No connection or "too many requests" on the replay say nothing about the first call.
        if _refused(error) and error.status != 429:
            raise
    return {"status": "pending"}


def _refused(error) -> bool:
    """A 4xx says Stripe did not do it; 409 only says the same key is still being worked on."""
    return error.status is not None and 400 <= error.status < 500 and error.status != 409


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
    if PanelOrder.objects.filter(pk=order_id, status__in=domain.OPEN_STATUSES).exists():
        try:
            with transaction.atomic():
                gateway.set_order_status(order_id, "cancelled", actor)
        except services.GatewayError:
            # The panel and the webhook can settle the same refund at once: the second one finds
            # the order cancelled already, which is what it wanted.
            if not _is_cancelled(order_id):
                raise
        # Nobody prepares it nor carries it any more.
        avance.settle(order_id, "cancelled", staff=actor)
    return True


def _is_cancelled(order_id) -> bool:
    return PanelOrder.objects.filter(pk=order_id, status="cancelled").exists()
