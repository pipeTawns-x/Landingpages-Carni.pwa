"""Start a card payment: only a checkout attempt is stored, then the session is created.

Eduardo's rule 1: "no se levanta ningún pedido, no se levanta absolutamente nada, ni se aparta
nada si no se paga". `start_checkout` stores the attempt through one SQL door,
`open_checkout_attempt`: it checks the closed lines Django sends (it never reprices) and the
store minimum, and stores the charge in minor units. No order, no reservation, no stock is
touched; the panel never sees an attempt. The paid order is born in the webhook
(`ventas.payments.webhook`). Stock is never a reason to refuse (rule 2).

Right before the provider is called, Django fixes the deadline of the session
(`session_deadline`: at least `checkout_minutes`, never less than 30, after the moment the session
is created, and at most 24 hours); `attach_checkout_attempt_session` remembers it. If the provider
fails before a session exists, `abandon_checkout_attempt` closes the attempt; the caller answers
502. Nothing is retried in a loop.

`start_checkout` is a domain function with no view in it, so another channel can call it with
`channel="whatsapp"` and send the URL as a payment link.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from django.conf import settings
from django.utils import timezone

from ventas import services
from ventas.checkout_total import OrderQuote, QuoteRefused
from ventas.payments import gateway as provider_port

logger = logging.getLogger("ventas.payments")

PROVIDER = "stripe"
DELIVERY_ITEM = "Envío a domicilio"
# Stripe: `expires_at` "can be anywhere from 30 minutes to 24 hours after Checkout Session
# creation". The session is created a moment after the deadline is computed, so the deadline
# carries a margin (network time and clock skew) and is rounded up to the second.
# F3: the browser is only ever sent here. A session URL anywhere else is refused, whatever the
# provider (or a compromised response) says.
STRIPE_CHECKOUT_ORIGIN = "https://checkout.stripe.com/"
MIN_CHECKOUT_MINUTES = 30
MAX_SESSION = timedelta(hours=24)
DEADLINE_MARGIN = timedelta(minutes=2)


class CheckoutFailed(Exception):
    """The provider failed after the attempt was stored; the attempt is already abandoned."""


@dataclass(frozen=True)
class Customer:
    name: str
    phone: str
    address: str = ""
    notes: str = ""


@dataclass(frozen=True)
class StartedCheckout:
    attempt_id: object
    url: str


def minor_units(amount: Decimal) -> int:
    """Centavos or cents: Stripe's `unit_amount` and `amount_total` are whole minor units."""
    return int((amount * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _money(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")


def closed_lines(quote: OrderQuote) -> list[dict[str, object]]:
    """The lines in the shape `open_checkout_attempt` checks (`order_items` columns).

    `unit_price` is the price of one piece for a line of pieces and the price per kilo (with the
    promotion) otherwise; `pieces` only goes with a line of pieces.
    """
    lines = []
    for line in quote.lines:
        pieces = line.mode == "pieces"
        # An estimated cut (pieces priced per kilo) has no price of one piece: it is charged, and
        # stored, at the price per kilo, as the store quotes it.
        by_piece = pieces and line.unit_price is not None
        lines.append(
            {
                "product_id": line.product_id,
                "sale_mode": line.mode,
                "quantity_kg": format(line.weight_kg, "f"),
                "pieces": line.quantity if pieces else None,
                "unit_price": _money(line.unit_price if by_piece else line.price_per_kg),
                "line_total_mxn": _money(line.total),
                "discount_mxn": "0.00",
            }
        )
    return lines


def _line_items(quote: OrderQuote, amount_minor: int) -> list[tuple[str, int]]:
    """One item per line plus the delivery, adding up to exactly what the database stored.

    In pesos each item is its line total. In dollars each item is its share of the total at the
    rate, and the last one absorbs the cent of rounding, so the session charges `amount_minor`.
    """
    items = [(name, line.total) for name, line in zip(quote.names, quote.lines, strict=True)]
    if quote.delivery_fee_mxn:
        items.append((DELIVERY_ITEM, quote.delivery_fee_mxn))
    if quote.currency == "USD":
        shares = [minor_units(total / quote.house_rate) for _, total in items]
    else:
        shares = [minor_units(total) for _, total in items]
    shares[-1] += amount_minor - sum(shares)
    return [(name, share) for (name, _), share in zip(items, shares, strict=True)]


def session_deadline(checkout_minutes: int, now: datetime | None = None) -> datetime:
    """The `expires_at` of a session created right after `now`: the window plus the margin,
    rounded up to a whole second, and never more than 24 hours after `now`."""
    now = now or timezone.now()
    minutes = max(int(checkout_minutes or MIN_CHECKOUT_MINUTES), MIN_CHECKOUT_MINUTES)
    deadline = now + timedelta(minutes=minutes) + DEADLINE_MARGIN
    if deadline.microsecond:
        deadline = deadline.replace(microsecond=0) + timedelta(seconds=1)
    return min(deadline, (now + MAX_SESSION).replace(microsecond=0))


def start_checkout(
    quote: OrderQuote, customer: Customer, *, channel: str = "web", account: UUID | None = None
):
    """Store the attempt, then ask for a session. No order exists until the webhook.

    `account` is the Supabase id of who pays, from `cuentas.identidad.cuenta_de`; None for a guest.

    Raises `QuoteRefused` (not payable, or the database refused it: minimum, limits, phone),
    `PaymentsNotConfigured` (no secret key: checked before anything is written) and
    `CheckoutFailed` (the provider).
    """
    if not quote.payable:
        raise QuoteRefused(quote.blocking[0])
    provider = provider_port.get_provider()
    gateway = services.get_gateway()
    try:
        stored = gateway.open_checkout_attempt(
            lines=closed_lines(quote),
            shipping_mxn=quote.delivery_fee_mxn or Decimal("0.00"),
            currency=quote.currency,
            fx_rate=quote.house_rate,
            customer_name=customer.name,
            customer_phone=customer.phone,
            user_id=account,
            delivery_type=quote.delivery_type,
            delivery_address={"text": customer.address} if customer.address else {},
            notes=customer.notes,
            channel=channel,
            provider=PROVIDER,
        )
    except services.GatewayError as error:
        raise QuoteRefused(error.code) from None
    attempt_id = stored["attempt_id"]
    # Counted from now, right before the call, not from the moment the attempt was stored.
    expires_at = session_deadline(stored.get("checkout_minutes"))
    try:
        session = provider.create_checkout(
            attempt_id=attempt_id,
            currency=stored["currency"],
            line_items=_line_items(quote, int(stored["amount_minor"])),
            expires_at=expires_at,
            success_url=f"{settings.STORE_ORIGIN}/pedido/confirmado/"
            "?session_id={CHECKOUT_SESSION_ID}",
            cancel_url=f"{settings.STORE_ORIGIN}/carrito/",
        )
    except provider_port.PaymentProviderError:
        outcome = gateway.abandon_checkout_attempt(attempt_id)
        logger.error("Checkout attempt %s failed at the provider: %s", attempt_id, outcome)
        raise CheckoutFailed(attempt_id) from None
    if not isinstance(session.url, str) or not session.url.startswith(STRIPE_CHECKOUT_ORIGIN):
        # Never log the URL itself: it is what was refused.
        outcome = gateway.abandon_checkout_attempt(attempt_id)
        logger.error("Attempt %s got a session URL outside Stripe: %s", attempt_id, outcome)
        raise CheckoutFailed(attempt_id)
    gateway.attach_checkout_attempt_session(attempt_id, session.session_id, expires_at)
    return StartedCheckout(attempt_id=attempt_id, url=session.url)
