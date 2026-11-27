"""The Stripe webhook: a signed event confirms or expires one order, once (contract §2.6).

The whole decision runs in one SQL transaction, in the doors of 20261126000002:
`confirm_order_payment` records the event id (idempotency by event), locks the payment row by
session and the order (`FOR UPDATE`), checks amount, currency and order (`mismatch` otherwise),
and calls `set_order_status(confirmed)`, which locks the products by ascending id and deducts
exactly what was sold. A payment that arrives without stock, or after its order expired or was
cancelled, comes back as `refund_pending` (contract §10.1): Django then asks the provider for
the refund with `Idempotency-Key: refund-<payment_intent>` and settles it (`settle_refund`); if
the refund fails the payment stays `refund_pending` for the sweep. `expire_order_payment`
cancels a pending order whose session expired.
"""

import logging
import uuid
from dataclasses import dataclass

from ventas import services
from ventas.models import OrderPayment
from ventas.payments import config
from ventas.payments import gateway as provider_port

logger = logging.getLogger("ventas.payments")

COMPLETED = "checkout.session.completed"
EXPIRED = "checkout.session.expired"


class EventIgnored(Exception):
    """The event is valid but has nothing to do here (200 without effect)."""


def _session_of(event: dict) -> dict:
    data = event.get("data") if isinstance(event, dict) else None
    session = data.get("object") if isinstance(data, dict) else None
    if not isinstance(session, dict) or not isinstance(session.get("id"), str):
        raise EventIgnored("an event without a session")
    return session


def _order_named(session: dict):
    """The order the session names, only when `client_reference_id` and `metadata` agree."""
    metadata = session.get("metadata") if isinstance(session.get("metadata"), dict) else {}
    reference = session.get("client_reference_id")
    if not isinstance(reference, str) or metadata.get("order_id") != reference:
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
    if kind not in (COMPLETED, EXPIRED) or event_id is None:
        logger.info("Stripe event of type %s ignored", kind)
        return "ignored"
    session = _session_of(event)
    gateway = services.get_gateway()
    if kind == EXPIRED:
        return gateway.expire_order_payment(event_id, session["id"])
    return settle_paid_session(gateway, event_id, session).outcome


@dataclass(frozen=True)
class Settled:
    """What one paid session ended in, and whether its refund was made and settled."""

    outcome: str
    refunded: bool = False


def settle_paid_session(gateway, event_id: str, session: dict) -> Settled:
    """Confirm a paid session through `confirm_order_payment` and act on its outcome.

    The webhook calls it with Stripe's event id; the sweep calls it with `sweep-<session_id>` for
    a session Stripe reports complete while ours is still open (a lost webhook), so a second run,
    or the real event arriving late, is a `duplicate_event` or `already_processed`.
    `refund_pending` asks for the refund at once; without a payment_intent the store cannot ask,
    so it is logged for manual action and never skipped in silence.
    """
    if session.get("payment_status") != "paid":
        return Settled("not_paid")
    amount = session.get("amount_total")
    intent = _text(session.get("payment_intent"))
    outcome = gateway.confirm_order_payment(
        event_id,
        session["id"],
        _order_named(session),
        amount if isinstance(amount, int) and not isinstance(amount, bool) else None,
        _text(session.get("currency")),
        intent,
    )
    if outcome == "refund_pending":
        if intent is None:
            logger.error(
                "Session %s owes a refund but carries no payment_intent: refund it by hand",
                session["id"],
            )
            return Settled(outcome)
        return Settled(outcome, refunded=_refund(gateway, session["id"], intent))
    if outcome == "mismatch":
        logger.error("Stripe session %s does not match its stored charge", session["id"])
    return Settled(outcome)


def _refund(gateway, session_id: str, intent: str) -> bool:
    """Ask for the refund and settle it; False leaves it `refund_pending` for the sweep."""
    payment = OrderPayment.objects.filter(session_id=session_id).first()
    try:
        provider_port.get_provider().refund(intent, f"refund-{intent}")
    except (provider_port.PaymentProviderError, config.PaymentsNotConfigured):
        logger.error("Refund of session %s failed; it stays refund_pending", session_id)
        return False
    if payment is None:
        return False
    return gateway.settle_refund(payment.order_id) == "refunded"
