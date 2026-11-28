"""A double of the checkout doors of datos: the order is born paid (Eduardo's rules 1 and 2).

The steps follow the SQL contract (docs/contratos/pagos-y-entrega.md): `open_checkout_attempt`
stores only the attempt (no order, no reservation, no stock); `complete_checkout_attempt` records
the event, locks the attempt by session, checks the attempt, the amount and the currency, then
creates the paid order and its payment and deducts the stock with the products locked by
ascending id. A short line takes what is there (the stock never goes below zero) and flags the
order second batch: the sale is never refused for stock. `ventas.tests.support.FakeGateway` and
the payment tests share it, so the double offers every method the real gateway does.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from unittest import mock

from django.db import models, transaction
from django.utils import timezone

from inventory.models import Product
from ventas.models import (
    CheckoutMismatch,
    OrderPayment,
    PanelOrder,
    PaymentEvent,
    ShopSettings,
    StockMovement,
)
from ventas.services import GatewayError

ZERO = Decimal("0.000")


@dataclass
class Attempt:
    """One row of `checkout_attempts`, kept by the double: Django has no model for the table
    (the django role has no privilege on it), so the double holds it in memory."""

    id: uuid.UUID
    provider: str
    currency: str
    amount_minor: int
    total_mxn: Decimal
    total_usd: Decimal | None
    fx_rate_used: Decimal | None
    shipping_mxn: Decimal
    lines: list
    customer_name: str
    customer_phone: str
    user_id: object
    delivery_type: str
    delivery_address: dict
    notes: str | None
    channel: str
    status: str = "open"
    session_id: str | None = None
    order_id: uuid.UUID | None = None
    expires_at: datetime | None = None
    created_at: datetime = field(default_factory=timezone.now)

    @property
    def pk(self):
        return self.id


class PaymentDoors:
    """Mixin: keeps its own record of calls (`opened`, `completed`)."""

    @property
    def opened(self):
        """Every `open_checkout_attempt` call, in order (empty until the first)."""
        return self.__dict__.setdefault("_opened", [])

    @property
    def attempts(self):
        """The attempts stored, by id, in the order they were opened."""
        return self.__dict__.setdefault("_attempts", {})

    def attempt(self, session_id=None):
        """The one attempt (or the one of `session_id`): what the tests read."""
        if session_id is None:
            (only,) = self.attempts.values()
            return only
        return next((a for a in self.attempts.values() if a.session_id == session_id), None)

    @property
    def results(self):
        """Every `checkout_attempt_result` call, in order."""
        return self.__dict__.setdefault("_results", [])

    @property
    def completed(self):
        """Every `complete_checkout_attempt` call, in order (empty until the first)."""
        return self.__dict__.setdefault("_completed", [])

    def open_checkout_attempt(self, **attempt):
        """Store the attempt: the closed lines, the customer and the charge. Nothing else."""
        self.opened.append(attempt)
        total = sum(Decimal(line["line_total_mxn"]) for line in attempt["lines"])
        total += Decimal(attempt["shipping_mxn"])
        usd = None
        if attempt["currency"] == "USD":
            usd = (total / attempt["fx_rate"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        amount_minor = int((usd if usd is not None else total) * 100)
        row = Attempt(
            id=uuid.uuid4(),
            provider=attempt["provider"],
            currency=attempt["currency"].lower(),
            amount_minor=amount_minor,
            total_mxn=total,
            total_usd=usd,
            fx_rate_used=attempt["fx_rate"],
            shipping_mxn=attempt["shipping_mxn"],
            lines=attempt["lines"],
            customer_name=attempt["customer_name"],
            customer_phone=attempt["customer_phone"],
            user_id=attempt["user_id"],
            delivery_type=attempt["delivery_type"],
            delivery_address=attempt["delivery_address"],
            notes=attempt["notes"] or None,
            channel=attempt["channel"],
        )
        self.attempts[row.id] = row
        return {
            "attempt_id": row.pk,
            "total_mxn": str(total),
            "total_usd": None if usd is None else str(usd),
            "amount_minor": amount_minor,
            "currency": row.currency,
            "checkout_minutes": ShopSettings.current().checkout_minutes,
        }

    def attach_checkout_attempt_session(self, attempt_id, session_id, expires_at):
        attempt = self.attempts.get(attempt_id)
        if attempt is None:
            raise GatewayError("attempt_not_found")
        if attempt.session_id == session_id:
            return
        if attempt.status != "open" or attempt.session_id is not None:
            raise GatewayError("session_already_set")
        if self.attempt(session_id) is not None:
            raise GatewayError("invalid_session")
        attempt.session_id, attempt.expires_at = session_id, expires_at

    def abandon_checkout_attempt(self, attempt_id):
        attempt = self.attempts.get(attempt_id)
        if attempt is None:
            return "unknown_attempt"
        if attempt.session_id is not None:
            return "has_session"
        if attempt.status != "open":
            return "already_processed"
        self._close(attempt, "abandoned")
        return "abandoned"

    def _record(self, event_id, kind, order_id=None):
        if PaymentEvent.objects.filter(pk=event_id).exists():
            return False
        models.Model.save(
            PaymentEvent(event_id=event_id, type=kind, order_id=order_id), force_insert=True
        )
        return True

    def _close(self, attempt, status, **fields):
        for name, value in {"status": status, **fields}.items():
            setattr(attempt, name, value)

    def complete_checkout_attempt(self, event_id, session_id, attempt_id, amount, currency, intent):
        self.completed.append((event_id, session_id, attempt_id, amount, currency, intent))
        with transaction.atomic():
            if not self._record(event_id, "checkout.session.completed"):
                return {"outcome": "duplicate_event", "order_id": None, "second_batch": False}
            attempt = self.attempt(session_id)
            if attempt is None:
                return {"outcome": "unknown_session", "order_id": None, "second_batch": False}
            # A late payment of an expired attempt still creates the order: the money is in.
            if attempt.status in ("completed", "mismatch"):
                return {
                    "outcome": "already_processed",
                    "order_id": attempt.order_id,
                    "second_batch": False,
                }
            # The order of 20261128000001: attempt, then amount, then currency.
            reason = (
                "attempt"
                if attempt_id != attempt.pk
                else "amount"
                if amount != attempt.amount_minor
                else "currency"
                if currency != attempt.currency
                else None
            )
            if reason is not None:
                self._close(attempt, "mismatch")
                models.Model.save(
                    CheckoutMismatch(
                        attempt_id=attempt.pk,
                        session_id=session_id,
                        event_id=event_id,
                        payment_intent_id=intent,
                        reason=reason,
                        expected_amount_minor=attempt.amount_minor,
                        paid_amount_minor=amount,
                        expected_currency=attempt.currency,
                        paid_currency=currency,
                    ),
                    force_insert=True,
                )
                return {"outcome": "mismatch", "reason": reason}
            order_id = uuid.uuid4()
            shortfalls = self._deduct(order_id, attempt.lines)
            second_batch = bool(shortfalls)
            now = timezone.now()
            order = PanelOrder(
                order_id=order_id,
                status="confirmed",
                channel=attempt.channel,
                customer_name=attempt.customer_name,
                customer_phone=attempt.customer_phone,
                delivery_type=attempt.delivery_type,
                delivery_address=attempt.delivery_address,
                notes=attempt.notes,
                payment_method="tarjeta",
                currency=attempt.currency.upper(),
                total_mxn=attempt.total_mxn,
                total_usd=attempt.total_usd,
                fx_rate_used=attempt.fx_rate_used,
                created_at=now,
                updated_at=now,
                lines=attempt.lines,
                second_batch=second_batch,
                shortfalls=shortfalls,
            )
            models.Model.save(order, force_insert=True)
            payment = OrderPayment(
                order_id=order_id,
                provider=attempt.provider,
                session_id=session_id,
                payment_intent_id=intent,
                amount_minor=attempt.amount_minor,
                currency=attempt.currency,
                status="paid",
                paid_at=now,
            )
            models.Model.save(payment, force_insert=True)
            self._close(attempt, "completed", order_id=order_id)
        return {"outcome": "paid", "order_id": order_id, "second_batch": second_batch}

    def _deduct(self, order_id, lines):
        """Take the stock like `_order_stock_split` and `_take_order_stock` (20261128000001).

        Per product sold, in ascending id, with the rows locked: only products that track stock or
        have a source count. The need is in the product's `stock_unit` (pieces or kilos). Its own
        stock goes first (when it tracks stock); the rest comes from the source in exact kilos
        (pieces times the standard piece weight; whole pieces only); what nobody covers is owed.
        Returns what is owed, one row per product, as `panel_orders.shortfalls` lists it.
        """
        from inventory.models import StoreCutSpec

        needs = {}
        for line in lines:
            needs.setdefault(line["product_id"], []).append(line)
        ids = sorted(needs)
        products = {p.pk: p for p in Product.objects.select_for_update().filter(pk__in=ids)}
        sources = {
            p.pk: p
            for p in Product.objects.select_for_update().filter(
                pk__in=[p.source_product_id for p in products.values() if p.source_product_id]
            )
        }
        used = {}
        shortfalls = []

        def take(holder, qty, sold):
            used[holder.pk] = used.get(holder.pk, ZERO) + qty
            Product.objects.filter(pk=holder.pk).update(stock=holder.stock - used[holder.pk])
            models.Model.save(
                StockMovement(
                    product_id=holder.pk,
                    delta=-qty,
                    reason="sale",
                    order_id=order_id,
                    via_product_id=None if holder.pk == sold.pk else sold.pk,
                ),
                force_insert=True,
            )

        for product_id in ids:
            product = products[product_id]
            if not product.track_stock and product.source_product_id is None:
                continue
            piece = product.stock_unit == "piece"
            need = sum(
                (
                    Decimal(line.get("pieces") or 0) if piece else Decimal(line["quantity_kg"])
                    for line in needs[product_id]
                ),
                ZERO,
            )
            if need <= 0:
                continue
            own = ZERO
            if product.track_stock:
                available = max(product.stock - used.get(product_id, ZERO), ZERO)
                own = min(available, need)
                if own > 0:
                    take(product, own, product)
            rest = need - own
            if rest > 0 and product.source_product_id is not None:
                source = sources[product.source_product_id]
                spec = StoreCutSpec.objects.filter(product_id=product_id).first()
                piece_kg = spec.avg_piece_weight_kg if spec else None
                if not (piece and piece_kg is None):
                    rest_kg = (rest * piece_kg if piece else rest).quantize(Decimal("0.001"))
                    available = max(source.stock - used.get(source.pk, ZERO), ZERO)
                    if available >= rest_kg:
                        given, given_kg = rest, rest_kg
                    elif piece:
                        given = min(
                            (available / piece_kg).to_integral_value(rounding="ROUND_FLOOR"), rest
                        )
                        given_kg = (given * piece_kg).quantize(Decimal("0.001"))
                    else:
                        given, given_kg = available, available
                    if given_kg > 0:
                        take(source, given_kg, product)
                    rest -= given
            if rest > 0:
                shortfalls.append(
                    {
                        "product_id": product_id,
                        "product_name": product.name,
                        "short_qty": format(rest.quantize(Decimal("0.001")), "f"),
                    }
                )
        return shortfalls

    def expire_checkout_attempt(self, event_id, session_id):
        if not self._record(event_id, "checkout.session.expired"):
            return "duplicate_event"
        attempt = self.attempt(session_id)
        if attempt is None:
            return "unknown_session"
        if attempt.status != "open":
            return "already_processed"
        self._close(attempt, "expired")
        return "expired"

    def checkout_attempt_result(self, attempt_id):
        self.results.append(attempt_id)
        attempt = self.attempts.get(uuid.UUID(str(attempt_id)))
        if attempt is None:
            return {"status": "not_found"}
        if attempt.status != "completed":
            return {"status": attempt.status}
        order = PanelOrder.objects.get(pk=attempt.order_id)
        return {
            "status": "completed",
            "order_id": str(order.pk),
            "public_ref": "7K3MQ9XA",
            "second_batch": order.second_batch,
        }

    def settle_refund(self, order_id):
        payment = OrderPayment.objects.filter(order_id=order_id, status="refund_pending").first()
        if payment is None:
            return "not_pending"
        payment.status = "refunded"
        models.Model.save(payment, update_fields=["status"])
        return "refunded"


class StockDoors:
    """Mixin: the stock functions of 20261126000001, applied by the ORM door of the same rules."""

    def set_product_availability(self, product_id, state, hhmm, staff_ref):
        from inventory import availability

        with mock.patch.object(availability.connection, "vendor", "sqlite"):
            state, at = availability.set_availability(product_id, state, hhmm, staff_ref)
        return {"product_id": product_id, "availability": state, "available_from": at}

    def change_product_stock(self, product_id, mode, qty, reason, staff_ref):
        from inventory import stock

        with mock.patch.object(stock, "_on_postgres", return_value=False):
            outcome = stock.change_stock(product_id, mode, qty, reason, staff_ref)
        return outcome.stocks[product_id]

    def transfer_product_stock(self, from_id, to_id, qty, to_qty, reason, staff_ref):
        from inventory import stock

        with mock.patch.object(stock, "_on_postgres", return_value=False):
            outcome = stock.transfer_stock(from_id, to_id, qty, to_qty, reason, staff_ref)
        return {
            "from_product_id": from_id,
            "from_stock": str(outcome.stocks[from_id]),
            "to_product_id": to_id,
            "to_stock": str(outcome.stocks[to_id]),
        }
