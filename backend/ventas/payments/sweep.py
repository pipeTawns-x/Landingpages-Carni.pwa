"""The sweep of unpaid orders (docs/contratos/pagos-y-entrega.md §2.7).

One service, two entry points: a bounded run in each `POST /pagos/checkout/` (after the body and
the customer validate, at most `REQUEST_STRIPE_CALLS` calls to Stripe) and the command
`manage.py expire_unpaid_orders` (no cap, for a cron). Every step goes through the SQL doors of
20261126000002, which lock and re-check the state, so running it twice changes nothing more.
Eduardo's rule: "Nunca queda dinero cobrado sin pedido".

1. An open payment whose deadline plus the grace of the reservation (10 min) is over, of a
   pending order (or of an order cancelled while it was open): Stripe is asked to expire the
   session, and refused, to read it back.
   - Expired -> `expire_order_payment` cancels the order and releases its reservation; for an
     order already cancelled it only ends the payment (20261126000005), so the row leaves the
     sweep.
   - Complete (the webhook was lost) -> reconciled through the webhook's own path,
     `webhook.settle_paid_session`, with the event id `sweep-<session_id>`: paid, refunded, or a
     mismatch for review.
2. An open payment that never got a session and is older than the checkout window plus the
   grace: `abandon_order_payment` cancels it. There is no session to ask Stripe about.
3. A `refund_pending` payment: the refund is asked again with `Idempotency-Key:
   refund-<payment_intent>` and settled with `settle_refund`. Without a payment_intent the store
   cannot ask: it is logged and reported for manual action, outside the `limit` of the refunds it
   can make, so it never blocks them.

A row Stripe could not resolve is attempted once per run and then moved behind the others with
`note_payment_attempt`, so it never starves the rows after it. When Stripe cannot be reached, or
the budget of the run is spent, the run stops asking it; the doors that need no provider still run.
"""

import logging
from dataclasses import dataclass, field
from datetime import timedelta

from django.db.models import Case, F, Q, When
from django.utils import timezone

from ventas import services
from ventas.models import OrderPayment, PanelOrder, ShopSettings
from ventas.payments import config, webhook
from ventas.payments import gateway as provider_port

logger = logging.getLogger("ventas.payments")

GRACE = timedelta(minutes=10)  # the grace of a reservation (contract §2.4)
REQUEST_LIMIT = 20  # payments looked at per checkout request (contract §2.7)
REQUEST_STRIPE_CALLS = 3  # calls to Stripe a checkout request may spend on the sweep
SWEEP_EVENT = "sweep-{session_id}"  # the event id of a completed session found by the sweep
ALREADY_REFUNDED = "charge_already_refunded"


@dataclass
class SweepReport:
    expired: list = field(default_factory=list)
    abandoned: list = field(default_factory=list)
    confirmed: list = field(default_factory=list)  # complete at Stripe, confirmed here
    refunded: list = field(default_factory=list)
    mismatched: list = field(default_factory=list)  # complete at Stripe, another amount: review
    manual: list = field(default_factory=list)  # refund owed without a payment_intent: by hand
    failed: list = field(default_factory=list)  # Stripe could not resolve it: next run
    skipped: list = field(default_factory=list)  # the budget of Stripe calls was spent

    @property
    def total(self) -> int:
        """Orders cancelled or confirmed plus refunds settled: what this run changed."""
        return len(self.expired) + len(self.abandoned) + len(self.confirmed) + len(self.refunded)


class OutOfBudget(Exception):
    """The run already spent its calls to Stripe."""


class _Provider:
    """The provider, asked for once and only when needed; off after it cannot be reached.

    `budget` caps the calls of one run (None: no cap). A spent budget raises `OutOfBudget`.
    """

    def __init__(self, budget: int | None = None):
        self._provider = None
        self.available = True
        self.budget = budget

    def get(self):
        if self.available and self._provider is None:
            try:
                self._provider = provider_port.get_provider()
            except config.PaymentsNotConfigured:
                self.available = False
        return self._provider if self.available else None

    def call(self, method, *args):
        """`(True, answer)` once the call was made, `(False, None)` when it could not be made
        (no secret key, or Stripe unreachable). A refusal (HTTP) is raised to the caller."""
        provider = self.get()
        if provider is None:
            return False, None
        if self.budget is not None:
            if self.budget <= 0:
                raise OutOfBudget
            self.budget -= 1
        try:
            return True, getattr(provider, method)(*args)
        except provider_port.PaymentProviderError as error:
            if error.status is None:
                self.available = False
                return False, None
            raise


def _door(door, *args):
    """One SQL door for one payment; a refusal is logged and the sweep goes on with the next."""
    try:
        return door(*args)
    except services.GatewayError as error:
        logger.error("Sweep: %s refused %s (%s)", door.__name__, args[-1], error.code)
        return None


def _pending_orders():
    return PanelOrder.objects.filter(status="pending").values("pk")


def _session(provider: _Provider, session_id: str) -> dict | None:
    """The session after asking Stripe to expire it: `status` expired, complete or open, with the
    fields Stripe reports. None when Stripe could not be asked or refused to read it back; each
    is tried once in this run. Raises `OutOfBudget`."""
    try:
        made, answer = provider.call("expire_checkout", session_id)
        if not made:
            return None
        return {"id": session_id, "status": "expired", **(answer or {})}
    except provider_port.PaymentProviderError:
        pass
    # Refused: the session is no longer open. Read it back to know how it ended.
    try:
        made, answer = provider.call("retrieve_checkout", session_id)
    except provider_port.PaymentProviderError:
        return None
    return {"id": session_id, **(answer or {})} if made else None


def _note(gateway, order_id) -> None:
    """Move a row Stripe could not resolve behind the others for the next run.

    Until 20261126000005 is applied the door does not exist: the row is not rotated, the run
    goes on (it is logged, the next row is still tried).
    """
    try:
        _door(gateway.note_payment_attempt, order_id)
    except services.GatewayFunctionMissing:
        logger.error("Sweep: public.note_payment_attempt is missing (20261126000005 not applied)")


def _reconcile(gateway, payment, session, report) -> None:
    """A session complete at Stripe and open here: confirm it like the webhook would."""
    event_id = SWEEP_EVENT.format(session_id=payment.session_id)
    try:
        settled = webhook.settle_paid_session(gateway, event_id, session)
    except services.GatewayError as error:
        logger.error("Sweep: confirming order %s was refused (%s)", payment.order_id, error.code)
        report.failed.append(payment.order_id)
        return
    if settled.outcome == "paid":
        report.confirmed.append(payment.order_id)
    elif settled.outcome == "refund_pending":
        if settled.refunded:
            report.refunded.append(payment.order_id)
        elif not session.get("payment_intent"):
            report.manual.append(payment.order_id)
        else:
            report.failed.append(payment.order_id)
    elif settled.outcome == "mismatch":
        report.mismatched.append(payment.order_id)


def _expire_sessions(gateway, provider, now, limit, report):
    payments = OrderPayment.objects.filter(
        status=OrderPayment.Status.OPEN,
        session_id__isnull=False,
        expires_at__lt=now - GRACE,
        order_id__in=PanelOrder.objects.filter(status__in=("pending", "cancelled")).values("pk"),
    )
    # Oldest deadline first; a row already attempted (touched after its deadline by
    # `note_payment_attempt`) waits behind the others, in the order it was last tried.
    payments = payments.annotate(
        turn=Case(
            When(updated_at__gt=F("expires_at"), then=F("updated_at")),
            default=F("expires_at"),
        )
    ).order_by("turn", "pk")[:limit]
    for payment in payments:
        try:
            session = _session(provider, payment.session_id)
        except OutOfBudget:
            report.skipped.append(payment.order_id)
            continue
        state = (session or {}).get("status")
        if state == "complete":
            _reconcile(gateway, payment, session, report)
        elif state == "expired" and (
            _door(gateway.expire_order_payment, None, payment.session_id) == "expired"
        ):
            report.expired.append(payment.order_id)
        elif state == "expired":
            _note(gateway, payment.order_id)  # the door refused or already settled it
        else:
            report.failed.append(payment.order_id)
            _note(gateway, payment.order_id)


def _abandon_stranded(gateway, now, limit, report):
    window = timedelta(minutes=ShopSettings.current().checkout_minutes)
    payments = OrderPayment.objects.filter(
        status=OrderPayment.Status.OPEN,
        session_id__isnull=True,
        created_at__lt=now - window - GRACE,
        order_id__in=_pending_orders(),
    ).order_by("created_at", "pk")[:limit]
    for payment in payments:
        if _door(gateway.abandon_order_payment, payment.order_id) == "expired":
            report.abandoned.append(payment.order_id)


def _retry_refunds(gateway, provider, limit, report):
    owed = OrderPayment.objects.filter(status=OrderPayment.Status.REFUND_PENDING)
    without_intent = Q(payment_intent_id__isnull=True) | Q(payment_intent_id="")
    # A row without payment_intent cannot be refunded by the store. It is reported every run, but
    # it is kept out of `limit`: an old one (a double payment, say) would otherwise sit at the head
    # of the queue forever and block every refund behind it (Chato, 2026-11-27).
    for payment in owed.filter(without_intent).order_by("updated_at", "pk")[:limit]:
        logger.error(
            "Order %s owes a refund but its payment has no payment_intent: refund it by hand",
            payment.order_id,
        )
        report.manual.append(payment.order_id)
    payments = owed.exclude(without_intent).order_by("updated_at", "pk")[:limit]
    for payment in payments:
        intent = payment.payment_intent_id
        try:
            done, _ = provider.call("refund", intent, f"refund-{intent}")
        except OutOfBudget:
            report.skipped.append(payment.order_id)
            continue
        except provider_port.PaymentProviderError as error:
            done = error.code == ALREADY_REFUNDED
        if not done:
            logger.error(
                "Refund of order %s failed again; it stays refund_pending", payment.order_id
            )
            report.failed.append(payment.order_id)
            _note(gateway, payment.order_id)
            continue
        if _door(gateway.settle_refund, payment.order_id) == "refunded":
            report.refunded.append(payment.order_id)


def sweep(
    limit: int | None = REQUEST_LIMIT, now=None, stripe_calls: int | None = None
) -> SweepReport:
    """Run the three steps once; `limit` caps each step and `stripe_calls` the calls to Stripe
    of the whole run (None: no cap, the command)."""
    now = now or timezone.now()
    gateway = services.get_gateway()
    provider = _Provider(budget=stripe_calls)
    report = SweepReport()
    _expire_sessions(gateway, provider, now, limit, report)
    _abandon_stranded(gateway, now, limit, report)
    _retry_refunds(gateway, provider, limit, report)
    if report.total or report.failed or report.manual or report.mismatched:
        logger.info(
            "Sweep: %s expired, %s abandoned, %s confirmed, %s refunded, %s mismatched, "
            "%s manual, %s failed, %s skipped",
            len(report.expired),
            len(report.abandoned),
            len(report.confirmed),
            len(report.refunded),
            len(report.mismatched),
            len(report.manual),
            len(report.failed),
            len(report.skipped),
        )
    return report
