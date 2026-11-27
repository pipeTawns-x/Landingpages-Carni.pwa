"""The sweep of unpaid orders (docs/contratos/pagos-y-entrega.md §2.7).

Eduardo (J2): "un barrido en cada pago y el comando `expire_unpaid_orders`. Debe ser idempotente;
libera el stock apartado y deja el pedido Cancelado. Si hubo cobro, reembolso con reintento. Nunca
queda dinero cobrado sin pedido."

Same doubles as test_payments: no network, the doors are the mirror of the SQL.
"""

from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.db import models
from django.utils import timezone

from ventas.models import OrderPayment
from ventas.payments import sweep
from ventas.payments.gateway import PaymentProviderError
from ventas.services import GatewayError
from ventas.tests.test_payments import WebhookCase


class SweepCase(WebhookCase):
    def stale(self, payment, minutes=11, **fields):
        """Move the deadline of a payment `minutes` into the past (the grace is 10)."""
        payment.expires_at = timezone.now() - timedelta(minutes=minutes)
        payment.created_at = timezone.now() - timedelta(minutes=minutes + 30)
        # attach_checkout_session wrote the row 30 minutes before its deadline.
        payment.updated_at = payment.created_at
        for name, value in fields.items():
            setattr(payment, name, value)
        models.Model.save(
            payment, update_fields=["expires_at", "created_at", "updated_at", *fields]
        )
        return payment

    def cancellations(self):
        return [move for move in self.gateway.moves if move[1] == "cancelled"]


class SweepCancelsTests(SweepCase):
    def test_the_sweep_cancels_an_expired_order_and_releases_its_stock(self):
        payment = self.stale(self.paid_order())

        sweep.sweep()

        self.assertEqual(self.order(payment).status, "cancelled")
        # The cancel goes through set_order_status, the door that releases the reservation.
        self.assertEqual(self.cancellations(), [(payment.order_id, "cancelled", "stripe")])
        payment.refresh_from_db()
        self.assertEqual(payment.status, "expired")
        self.assertEqual(self.provider.expired, [payment.session_id])

    def test_an_order_within_the_grace_is_left_alone(self):
        payment = self.stale(self.paid_order(), minutes=5)

        sweep.sweep()

        self.assertEqual(self.order(payment).status, "pending")
        self.assertEqual(self.provider.expired, [])

    def test_a_session_already_expired_at_stripe_is_cancelled_too(self):
        payment = self.stale(self.paid_order())
        self.provider.status[payment.session_id] = "expired"

        sweep.sweep()

        self.assertEqual(self.order(payment).status, "cancelled")

    def test_a_session_stripe_completed_is_not_cancelled(self):
        payment = self.stale(self.paid_order())
        self.provider.status[payment.session_id] = "complete"

        sweep.sweep()

        self.assertEqual(self.order(payment).status, "pending")
        payment.refresh_from_db()
        self.assertEqual(payment.status, "open")

    def test_a_payment_stranded_without_session_is_cancelled_without_stripe(self):
        # attach_checkout_session or abandon_order_payment failed: no session, no deadline.
        payment = self.stale(self.paid_order(), minutes=45, session_id=None)
        payment.expires_at = None
        models.Model.save(payment, update_fields=["expires_at"])

        sweep.sweep()

        self.assertEqual(self.order(payment).status, "cancelled")
        payment.refresh_from_db()
        self.assertEqual(payment.status, "expired")
        self.assertEqual(self.provider.expired, [])

    def test_a_fresh_payment_without_session_is_left_alone(self):
        payment = self.paid_order()
        payment.session_id, payment.expires_at = None, None
        models.Model.save(payment, update_fields=["session_id", "expires_at"])

        sweep.sweep()

        self.assertEqual(self.order(payment).status, "pending")

    def test_the_sweep_is_bounded(self):
        # Created first and aged after: each checkout POST already sweeps.
        first, second = self.paid_order(), self.paid_order()
        self.stale(first)
        self.stale(second, minutes=12)

        sweep.sweep(limit=1)

        self.assertEqual(self.order(second).status, "cancelled")
        self.assertEqual(self.order(first).status, "pending")


class SweepIdempotentTests(SweepCase):
    def test_a_second_run_changes_nothing(self):
        payment = self.stale(self.paid_order())
        sweep.sweep()
        moves, expired, refunds = list(self.gateway.moves), list(self.provider.expired), []

        report = sweep.sweep()

        self.assertEqual(self.gateway.moves, moves)
        self.assertEqual(self.provider.expired, expired)
        self.assertEqual(self.provider.refunds, refunds)
        self.assertEqual(report.total, 0)
        payment.refresh_from_db()
        self.assertEqual(payment.status, "expired")


class SweepRefundTests(SweepCase):
    def refund_pending(self):
        payment = self.paid_order()
        self.gateway.fail["confirm"] = GatewayError("insufficient_stock")
        self.provider.refund = mock.Mock(side_effect=PaymentProviderError("unreachable"))
        with self.assertLogs("ventas.payments", "ERROR"):
            self.deliver(self.event(payment))
        payment.refresh_from_db()
        self.assertEqual(payment.status, "refund_pending")
        return payment

    def test_a_failed_refund_is_retried_until_settled(self):
        payment = self.refund_pending()

        with self.assertLogs("ventas.payments", "ERROR"):
            sweep.sweep()
        payment.refresh_from_db()
        self.assertEqual(payment.status, "refund_pending")

        self.provider.refund = mock.Mock()
        sweep.sweep()
        payment.refresh_from_db()
        self.assertEqual(payment.status, "refunded")
        self.provider.refund.assert_called_once_with("pi_test_1", "refund-pi_test_1")

        sweep.sweep()
        self.provider.refund.assert_called_once()

    def test_a_refund_stripe_already_made_is_settled(self):
        payment = self.refund_pending()
        self.provider.refund = mock.Mock(
            side_effect=PaymentProviderError("http 400", status=400, code="charge_already_refunded")
        )

        sweep.sweep()

        payment.refresh_from_db()
        self.assertEqual(payment.status, "refunded")


class NoMoneyWithoutOrderTests(SweepCase):
    def test_a_payment_that_arrives_after_the_sweep_is_refunded(self):
        payment = self.stale(self.paid_order())
        sweep.sweep()

        self.deliver(self.event(payment, event_id="evt_late"))

        payment.refresh_from_db()
        self.assertEqual(self.order(payment).status, "cancelled")
        self.assertEqual(payment.status, "refunded")
        self.assertEqual(self.provider.refunds, [("pi_test_1", "refund-pi_test_1")])

    def test_every_charged_payment_has_its_order_or_its_refund(self):
        kept = self.paid_order()
        self.deliver(self.event(kept))
        late = self.stale(self.paid_order())
        sweep.sweep()
        self.deliver(self.event(late, event_id="evt_late", payment_intent="pi_test_2"))
        sweep.sweep()

        for payment in OrderPayment.objects.exclude(payment_intent_id=None):
            with self.subTest(payment=payment.pk):
                order = self.order(payment)
                paid_and_kept = payment.status == "paid" and order.status == "confirmed"
                self.assertTrue(paid_and_kept or payment.status == "refunded")


class SweepEntryPointsTests(SweepCase):
    def test_each_checkout_post_sweeps_first(self):
        stale = self.stale(self.paid_order())

        response = self.checkout()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.order(stale).status, "cancelled")

    def test_a_failing_sweep_never_blocks_the_checkout(self):
        with (
            mock.patch.object(sweep, "sweep", side_effect=GatewayError("boom")),
            self.assertLogs("ventas.payments", "ERROR"),
        ):
            response = self.checkout()

        self.assertEqual(response.status_code, 200)

    def test_the_command_sweeps_without_a_cap(self):
        payments = [self.paid_order() for _ in range(3)]
        for n, payment in enumerate(payments):
            self.stale(payment, minutes=11 + n)
        out = StringIO()

        call_command("expire_unpaid_orders", stdout=out)

        for payment in payments:
            self.assertEqual(self.order(payment).status, "cancelled")
        self.assertIn("3 expired", out.getvalue())

        out = StringIO()
        call_command("expire_unpaid_orders", stdout=out)
        self.assertIn("0 expired", out.getvalue())


class SweepReconcilesCompletedTests(SweepCase):
    """A session Stripe reports `complete` while our payment is still `open` (the webhook was
    lost): the sweep confirms it through the webhook's own path, never just counts it."""

    def complete_at_stripe(self, payment, **overrides):
        self.provider.status[payment.session_id] = "complete"
        self.provider.details[payment.session_id] = {
            "payment_status": "paid",
            "amount_total": payment.amount_minor,
            "currency": payment.currency,
            "client_reference_id": str(payment.order_id),
            "metadata": {"order_id": str(payment.order_id)},
            "payment_intent": "pi_lost_1",
            **overrides,
        }

    def test_a_lost_webhook_is_confirmed_by_the_sweep(self):
        payment = self.stale(self.paid_order())
        self.complete_at_stripe(payment)

        report = sweep.sweep()

        self.assertEqual(self.order(payment).status, "confirmed")
        payment.refresh_from_db()
        self.assertEqual(payment.status, "paid")
        self.assertEqual(payment.payment_intent_id, "pi_lost_1")
        self.assertEqual(report.confirmed, [payment.order_id])
        self.assertEqual(self.gateway.confirm_calls[-1][0], f"sweep-{payment.session_id}")

    def test_reconciling_twice_confirms_once(self):
        payment = self.stale(self.paid_order())
        self.complete_at_stripe(payment)

        sweep.sweep()
        sweep.sweep()

        confirmed = [move for move in self.gateway.moves if move[1] == "confirmed"]
        self.assertEqual(confirmed, [(payment.order_id, "confirmed", "stripe")])

    def test_a_completed_session_of_a_cancelled_order_is_refunded(self):
        payment = self.stale(self.paid_order())
        self.gateway.set_order_status(payment.order_id, "cancelled", "panel")
        self.complete_at_stripe(payment)

        report = sweep.sweep()

        payment.refresh_from_db()
        self.assertEqual(payment.status, "refunded")
        self.assertEqual(self.provider.refunds, [("pi_lost_1", "refund-pi_lost_1")])
        self.assertEqual(report.refunded, [payment.order_id])

    def test_a_completed_session_with_another_amount_is_a_mismatch(self):
        payment = self.stale(self.paid_order())
        self.complete_at_stripe(payment, amount_total=1)

        with self.assertLogs("ventas.payments", "ERROR"):
            report = sweep.sweep()

        payment.refresh_from_db()
        self.assertEqual(payment.status, "mismatch")
        self.assertEqual(report.mismatched, [payment.order_id])
        self.assertEqual(self.provider.refunds, [])


class SweepBudgetTests(SweepCase):
    def aged(self, count):
        """Create every order first and age them after: each checkout POST already sweeps."""
        payments = [self.paid_order() for _ in range(count)]
        return [self.stale(payment, minutes=11 + n) for n, payment in enumerate(payments)]

    def test_a_request_makes_at_most_three_calls_to_stripe(self):
        self.aged(5)

        report = sweep.sweep(limit=sweep.REQUEST_LIMIT, stripe_calls=sweep.REQUEST_STRIPE_CALLS)

        self.assertEqual(sweep.REQUEST_STRIPE_CALLS, 3)
        self.assertEqual(len(self.provider.calls), 3)
        self.assertEqual(len(report.expired), 3)
        self.assertEqual(len(report.skipped), 2)

    def test_the_command_has_no_budget(self):
        self.aged(5)

        call_command("expire_unpaid_orders", stdout=StringIO())

        self.assertEqual(len(self.provider.calls), 5)

    def test_the_checkout_sweeps_only_after_the_body_and_the_customer_validate(self):
        with mock.patch.object(sweep, "sweep") as swept:
            refused = self.checkout(self.body(customer={}))
            self.assertEqual(refused.status_code, 400)
            swept.assert_not_called()

            accepted = self.checkout()

        self.assertEqual(accepted.status_code, 200)
        swept.assert_called_once_with(
            limit=sweep.REQUEST_LIMIT, stripe_calls=sweep.REQUEST_STRIPE_CALLS
        )


class SweepRotationTests(SweepCase):
    def test_a_row_stripe_refuses_moves_behind_newer_ones(self):
        stuck, other = self.paid_order(), self.paid_order()
        self.stale(stuck, minutes=30)
        self.stale(other, minutes=11)
        self.provider.refused.add(stuck.session_id)

        first = sweep.sweep(limit=1)
        second = sweep.sweep(limit=1)

        self.assertEqual(first.failed, [stuck.order_id])
        self.assertEqual(self.gateway.noted, [stuck.order_id])
        self.assertEqual(second.expired, [other.order_id])
        self.assertEqual(self.order(other).status, "cancelled")

    def test_a_refused_row_is_not_retried_in_the_same_run(self):
        stuck = self.stale(self.paid_order())
        self.provider.refused.add(stuck.session_id)

        sweep.sweep()

        self.assertEqual(
            self.provider.calls, [("expire", stuck.session_id), ("retrieve", stuck.session_id)]
        )

    def test_without_the_rotation_door_the_run_still_finishes(self):
        # 20261126000005 not applied yet: the row is not rotated, the run goes on.
        from ventas.services import GatewayFunctionMissing

        stuck, other = self.paid_order(), self.paid_order()
        self.stale(stuck, minutes=30)
        self.stale(other, minutes=11)
        self.provider.refused.add(stuck.session_id)
        self.gateway.note_payment_attempt = mock.Mock(
            side_effect=GatewayFunctionMissing("public.note_payment_attempt")
        )

        with self.assertLogs("ventas.payments", "ERROR") as logs:
            report = sweep.sweep()

        self.assertEqual(report.failed, [stuck.order_id])
        self.assertEqual(report.expired, [other.order_id])
        self.assertIn("note_payment_attempt", "\n".join(logs.output))


class CancelledOrderPaymentTests(SweepCase):
    """An open payment whose order was cancelled while the customer paid: once its session
    expires at Stripe, `expire_order_payment` ends it (20261126000005), so it stops rotating."""

    def test_the_payment_ends_expired_and_leaves_the_sweep(self):
        payment = self.stale(self.paid_order())
        self.gateway.set_order_status(payment.order_id, "cancelled", "panel")
        moves = list(self.gateway.moves)

        first = sweep.sweep()
        second = sweep.sweep()

        payment.refresh_from_db()
        self.assertEqual(payment.status, "expired")
        self.assertEqual(first.expired, [payment.order_id])
        self.assertEqual(self.gateway.noted, [])
        self.assertEqual(second.total, 0)
        self.assertEqual(self.gateway.moves, moves)  # no stock moved: it took none


class RefundWithoutIntentTests(SweepCase):
    """A refund_pending payment without its payment_intent cannot be refunded by the store: it is
    reported for manual action, never skipped in silence."""

    def test_the_sweep_reports_it_for_manual_action(self):
        payment = self.paid_order()
        self.gateway.fail["confirm"] = GatewayError("insufficient_stock")
        self.deliver(self.event(payment, payment_intent=None))
        payment.refresh_from_db()
        self.assertEqual(payment.status, "refund_pending")

        with self.assertLogs("ventas.payments", "ERROR") as logs:
            report = sweep.sweep()

        self.assertEqual(report.manual, [payment.order_id])
        self.assertIn(str(payment.order_id), "\n".join(logs.output))

    def test_the_webhook_logs_it(self):
        payment = self.paid_order()
        self.gateway.fail["confirm"] = GatewayError("insufficient_stock")

        with self.assertLogs("ventas.payments", "ERROR") as logs:
            self.deliver(self.event(payment, payment_intent=None))

        self.assertIn("payment_intent", "\n".join(logs.output))
        self.assertEqual(self.provider.refunds, [])


class RefundWithoutIntentDoesNotBlockTests(SweepCase):
    """Chato, 2026-11-27: an old refund_pending row without payment_intent (a double payment the
    store cannot refund) must not block the refunds after it. It is reported every run, but it
    never takes a slot of `limit` from a refund the store can make."""

    def owed_refund(self, event_id, intent):
        payment = self.paid_order()
        self.gateway.fail["confirm"] = GatewayError("insufficient_stock")
        self.provider.refund = mock.Mock(side_effect=PaymentProviderError("unreachable"))
        with self.assertLogs("ventas.payments", "ERROR"):
            self.deliver(self.event(payment, event_id=event_id, payment_intent=intent))
        payment.refresh_from_db()
        self.assertEqual(payment.status, "refund_pending")
        return payment

    def test_a_refund_behind_an_unrefundable_row_is_still_made(self):
        stuck = self.owed_refund("evt_stuck", None)
        owed = self.owed_refund("evt_owed", "pi_test_2")
        stuck.updated_at = timezone.now() - timedelta(days=1)
        models.Model.save(stuck, update_fields=["updated_at"])
        self.provider.refund = mock.Mock()

        with self.assertLogs("ventas.payments", "ERROR"):
            first = sweep.sweep(limit=1)
        with self.assertLogs("ventas.payments", "ERROR"):
            second = sweep.sweep(limit=1)

        owed.refresh_from_db()
        self.assertEqual(owed.status, "refunded")
        self.provider.refund.assert_called_once_with("pi_test_2", "refund-pi_test_2")
        self.assertEqual(first.refunded + second.refunded, [owed.order_id])
        self.assertEqual(first.manual, [stuck.order_id])
        self.assertEqual(second.manual, [stuck.order_id])
