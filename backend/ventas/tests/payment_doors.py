"""A double of the payment doors of 20261126000002 and of the checkout order function.

The steps follow the SQL as written (record the event, lock the payment by session, check the
order, the amount and the currency, then `set_order_status`), applied to the mirrors the tests
read. `ventas.tests.support.FakeGateway` and the payment tests share it, so the double of the
gateway offers every method the real one does.
"""

import uuid
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from unittest import mock

from django.db import models, transaction
from django.utils import timezone

from ventas.models import OrderPayment, PanelOrder, PaymentEvent, ShopSettings
from ventas.services import GatewayError


class PaymentDoors:
    """Mixin: needs `set_order_status`; keeps its own record of calls."""

    def _payment_state(self):
        if not hasattr(self, "created"):
            self.created, self.reserved, self.confirm_calls = [], [], []
        if not hasattr(self, "abandoned"):
            self.abandoned = []
        if not hasattr(self, "noted"):
            self.noted = []
        if not hasattr(self, "fail"):
            self.fail = {}

    def create_checkout_order(self, **order):
        """`create_order_checkout`: store the pending order, reserve, open the payment."""
        self._payment_state()
        self.created.append(order)
        if "create_checkout_order" in self.fail:
            raise self.fail["create_checkout_order"]
        now = timezone.now()
        total = sum(Decimal(line["line_total_mxn"]) for line in order["lines"])
        total += Decimal(order["shipping_mxn"])
        usd = None
        if order["currency"] == "USD":
            usd = (total / order["fx_rate"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        row = PanelOrder(
            order_id=uuid.uuid4(),
            status="pending",
            channel=order["channel"],
            customer_name=order["customer_name"],
            customer_phone=order["customer_phone"],
            delivery_type=order["delivery_type"],
            delivery_address=order["delivery_address"],
            notes=order["notes"] or None,
            payment_method="tarjeta",
            currency=order["currency"],
            total_mxn=total,
            total_usd=usd,
            fx_rate_used=order["fx_rate"],
            created_at=now,
            updated_at=now,
            lines=order["lines"],
        )
        with transaction.atomic():
            models.Model.save(row, force_insert=True)
            expires_at = now + timedelta(minutes=ShopSettings.current().checkout_minutes)
            self.reserve_order_stock(row.pk, expires_at)
            amount_minor = int((usd if usd is not None else total) * 100)
            self.open_order_payment(
                row.pk, order["provider"], amount_minor, order["currency"].lower()
            )
        return {
            "order_id": row.pk,
            "public_ref": "7K3MQ9XA",
            "total_mxn": str(total),
            "total_usd": None if usd is None else str(usd),
            "amount_minor": amount_minor,
            "currency": order["currency"].lower(),
            "expires_at": expires_at,
            "checkout_minutes": ShopSettings.current().checkout_minutes,
        }

    def reserve_order_stock(self, order_id, expires_at):
        self._payment_state()
        if "reserve_order_stock" in self.fail:
            raise self.fail["reserve_order_stock"]
        self.reserved.append((order_id, expires_at))

    # The doors of 20261126000002, step by step as the SQL writes them.
    def open_order_payment(self, order_id, provider, amount_minor, currency):
        order = PanelOrder.objects.get(pk=order_id)
        if order.status != "pending":
            raise GatewayError("order_not_pending")
        total = order.total_usd if order.currency == "USD" else order.total_mxn
        if currency != order.currency.lower() or amount_minor != int(total * 100):
            raise GatewayError("amount_mismatch")
        payment = OrderPayment(
            order_id=order_id, provider=provider, amount_minor=amount_minor, currency=currency
        )
        models.Model.save(payment, force_insert=True)
        return payment.pk

    def attach_checkout_session(self, order_id, session_id, expires_at):
        """Remember the session and move the reservation to its deadline (20261126000003)."""
        self._payment_state()
        payment = OrderPayment.objects.get(order_id=order_id)
        if payment.session_id == session_id:
            return
        if payment.status != "open" or payment.session_id is not None:
            raise GatewayError("session_already_set")
        payment.session_id, payment.expires_at = session_id, expires_at
        models.Model.save(payment, update_fields=["session_id", "expires_at"])
        if PanelOrder.objects.get(pk=order_id).status == "pending":
            self.reserved.append((order_id, expires_at))

    def _record(self, event_id, kind, order_id):
        if PaymentEvent.objects.filter(pk=event_id).exists():
            return False
        models.Model.save(
            PaymentEvent(event_id=event_id, type=kind, order_id=order_id), force_insert=True
        )
        return True

    def _settle(self, payment, status, **fields):
        for name, value in {"status": status, **fields}.items():
            setattr(payment, name, value)
        models.Model.save(payment, update_fields=["status", *fields])

    def confirm_order_payment(self, event_id, session_id, order_id, amount, currency, intent):
        self._payment_state()
        self.confirm_calls.append((event_id, session_id, order_id, amount, currency, intent))
        if not self._record(event_id, "checkout.session.completed", order_id):
            return "duplicate_event"
        payment = OrderPayment.objects.filter(session_id=session_id).first()
        if payment is None:
            return "unknown_session"
        order = PanelOrder.objects.get(pk=payment.order_id)
        # An open payment of a pending order, or a payment that arrives after its order was
        # cancelled (expired, or open with a cancelled order), still has something to decide.
        open_case = payment.status == "open" and order.status in ("pending", "cancelled")
        late_case = payment.status == "expired" and order.status == "cancelled"
        if not (open_case or late_case):
            return "already_processed"
        if (order_id, amount, currency) != (
            payment.order_id,
            payment.amount_minor,
            payment.currency,
        ):
            self._settle(payment, "mismatch")
            return "mismatch"
        if order.status == "cancelled":
            self._settle(payment, "refund_pending", payment_intent_id=intent)
            return "refund_pending"
        try:
            self.set_order_status(payment.order_id, "confirmed", "stripe")
        except GatewayError as error:
            if error.code != "insufficient_stock":
                raise
            self.set_order_status(payment.order_id, "cancelled", "stripe")
            self._settle(payment, "refund_pending", payment_intent_id=intent)
            return "refund_pending"
        self._settle(payment, "paid", payment_intent_id=intent, paid_at=timezone.now())
        return "paid"

    def expire_order_payment(self, event_id, session_id):
        payment = OrderPayment.objects.filter(session_id=session_id).first()
        order_id = None if payment is None else payment.order_id
        if event_id is not None and not self._record(
            event_id, "checkout.session.expired", order_id
        ):
            return "duplicate_event"
        if payment is None:
            return "unknown_session"
        order = PanelOrder.objects.get(pk=payment.order_id)
        if payment.status != "open" or order.status not in ("pending", "cancelled"):
            return "already_processed"
        # 20261126000005: an order already cancelled moves no stock; only the payment ends.
        if order.status == "pending":
            self.set_order_status(payment.order_id, "cancelled", "stripe")
        self._settle(payment, "expired")
        return "expired"

    def abandon_order_payment(self, order_id):
        """The provider failed before a session existed: cancel the order, expire the payment."""
        self._payment_state()
        self.abandoned.append(order_id)
        payment = OrderPayment.objects.filter(order_id=order_id).first()
        if payment is None:
            return "unknown_order"
        if payment.session_id is not None:
            return "has_session"
        order = PanelOrder.objects.get(pk=order_id)
        if payment.status != "open" or order.status != "pending":
            return "already_processed"
        self.set_order_status(order_id, "cancelled", "checkout")
        self._settle(payment, "expired")
        return "expired"

    def note_payment_attempt(self, order_id):
        """20261126000005: bump updated_at of an open or refund_pending payment."""
        self._payment_state()
        self.noted.append(order_id)
        payment = OrderPayment.objects.filter(
            order_id=order_id, status__in=("open", "refund_pending")
        ).first()
        if payment is None:
            return "not_found"
        payment.updated_at = timezone.now()
        models.Model.save(payment, update_fields=["updated_at"])
        return "noted"

    def settle_refund(self, order_id):
        payment = OrderPayment.objects.filter(order_id=order_id, status="refund_pending").first()
        if payment is None:
            return "not_pending"
        self._settle(payment, "refunded")
        return "refunded"


class StockDoors:
    """Mixin: the stock functions of 20261126000001, applied by the ORM door of the same rules."""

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
