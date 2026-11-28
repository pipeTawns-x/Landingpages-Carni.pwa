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

from ventas import services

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
    return outcome or "unknown"
