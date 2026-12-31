"""The Stripe webhook: a signed `checkout.session.completed` gives birth to the paid order, once.

Eduardo's rule 1: the order is born paid. The whole decision runs in one SQL transaction, in the
door `complete_checkout_attempt` of datos: it records the event id (idempotency by event), locks
the attempt by session (`FOR UPDATE`), checks attempt, amount and currency (`mismatch` otherwise,
and no order), then creates the order already paid with its payment row and deducts the stock
with the products locked by ascending id. Rule 2: a short line never refuses the sale; the order
is flagged second batch. `checkout.session.expired` closes the attempt; there is nothing to
release because nothing was set aside.
"""

import logging
import uuid

from django.db import transaction

from ventas import services

logger = logging.getLogger("ventas.payments")

COMPLETED = "checkout.session.completed"
EXPIRED = "checkout.session.expired"
# A refund Stripe answered `pending` reaches its final state here (both names Stripe sends).
# Stripe announces a refund with `refund.created`; one that settles at once may send no other.
REFUND_UPDATED = ("refund.created", "refund.updated", "refund.failed", "charge.refund.updated")
FINAL_REFUND = {"succeeded": "succeeded", "failed": "failed", "canceled": "failed"}


class EventIgnored(Exception):
    """The event is valid but has nothing to do here (200 without effect)."""


def _session_of(event: dict) -> dict:
    data = event.get("data") if isinstance(event, dict) else None
    session = data.get("object") if isinstance(data, dict) else None
    if not isinstance(session, dict) or not isinstance(session.get("id"), str):
        raise EventIgnored("an event without a session")
    return session


def _attempt_named(session: dict):
    """The attempt the session names, only when `client_reference_id` and `metadata` agree."""
    metadata = session.get("metadata") if isinstance(session.get("metadata"), dict) else {}
    reference = session.get("client_reference_id")
    if not isinstance(reference, str) or metadata.get("attempt_id") != reference:
        return None
    try:
        return uuid.UUID(reference)
    except ValueError:
        return None


def _text(value):
    return value if isinstance(value, str) and value else None


def handle(event: dict) -> str:
    """Apply one verified event; return its outcome. A database failure propagates, so the view
    answers 500 and Stripe retries (the transaction forgot the event too)."""
    event_id, kind = _text(event.get("id")), event.get("type")
    if kind in REFUND_UPDATED and event_id is not None:
        return refund_updated(services.get_gateway(), event_id, event)
    if kind not in (COMPLETED, EXPIRED) or event_id is None:
        logger.info("Stripe event of type %s ignored", kind)
        return "ignored"
    session = _session_of(event)
    gateway = services.get_gateway()
    if kind == EXPIRED:
        return gateway.expire_checkout_attempt(event_id, session["id"])
    return complete_paid_session(gateway, event_id, session)


def complete_paid_session(gateway, event_id: str, session: dict) -> str:
    """Turn a paid session into its order through `complete_checkout_attempt`."""
    if session.get("payment_status") != "paid":
        return "not_paid"
    amount = session.get("amount_total")
    result = gateway.complete_checkout_attempt(
        event_id,
        session["id"],
        _attempt_named(session),
        amount if isinstance(amount, int) and not isinstance(amount, bool) else None,
        _text(session.get("currency")),
        _text(session.get("payment_intent")),
    )
    outcome = result.get("outcome") if isinstance(result, dict) else None
    if outcome == "mismatch":
        logger.error("Stripe session %s does not match its stored charge", session["id"])
    elif outcome == "paid" and result.get("second_batch"):
        logger.warning("Order %s was paid short of stock: second batch", result.get("order_id"))
    if outcome == "paid" and result.get("order_id"):
        _issue_code(gateway, result["order_id"])
    return outcome or "unknown"


def _issue_code(gateway, order_id):
    """§6.1: the paid order gets its delivery code. A failure never undoes the payment: the
    order exists, and without a code only the administrator closes it. The code itself is never
    logged."""
    from ventas import delivery

    try:
        delivery.issue(order_id, gateway)
    except (services.GatewayError, services.GatewayUnavailable):
        logger.exception("The delivery code of order %s was not issued", order_id)


def refund_updated(gateway, event_id: str, event: dict) -> str:
    """Move a `requested` refund to succeeded or failed (`record_refund_result`), once per event,
    and cancel the order when the succeeded refunds cover its charge. One that had succeeded can
    still fail days later (`reversed`). The event, its result and the cancellation are one
    transaction: a failure forgets the event, so Stripe's retry applies it. Logs only ids and
    states."""
    from ventas import loyalty
    from ventas.models import OrderRefund
    from ventas.payments import refund as refunds

    data = event.get("data") if isinstance(event.get("data"), dict) else {}
    refund = data.get("object") if isinstance(data.get("object"), dict) else {}
    metadata = refund.get("metadata") if isinstance(refund.get("metadata"), dict) else {}
    status = FINAL_REFUND.get(refund.get("status"))
    raw_id = metadata.get("refund_id")
    if status is None or not (isinstance(raw_id, str) and raw_id.isdecimal()):
        return "ignored"  # still pending, or a refund the store did not ask for
    row = OrderRefund.objects.filter(pk=int(raw_id)).first()
    if row is None:
        return "unknown_refund"
    failure = refund.get("failure_reason") if status == "failed" else None
    with transaction.atomic():
        if not gateway.record_payment_event(event_id, event.get("type"), row.order_id):
            return "duplicate_event"
        outcome = gateway.record_refund_result(row.id, _text(refund.get("id")), status, failure)
        covered = status == "succeeded" and refunds.cancel_if_covered(
            gateway, row.order_id, "stripe"
        )
        if covered and outcome == "recorded":
            loyalty.take_back(row.order_id, "stripe", gateway)
    if outcome == "reversed":
        # The bank sent the money back days later: Inicio asks for attention on it.
        logger.error("Refund %s of order %s failed after it went through", row.id, row.order_id)
    else:
        logger.info("Refund %s of order %s: %s (%s)", row.id, row.order_id, status, outcome)
    return outcome
