"""Giving back all the money of a delivered order takes the points it earned off the account.

Once per order and never below zero, through the same door the panel adjusts points with
(`adjust_loyalty_points`), so the ledger says what happened.
"""

import uuid
from unittest import mock

from django.contrib.messages import get_messages
from django.db import models
from django.urls import reverse

from api.tests.test_cuenta import make_account, save_row
from panel.tests import sign_in_as_panel_admin
from ventas.models import LoyaltyCustomer, LoyaltyMovement, OrderRefund, PanelOrder
from ventas.payments import refund as refunds
from ventas.services import GatewayError
from ventas.tests.test_payments import WebhookCase

ANA = uuid.UUID("00000000-0000-4000-8000-00000000a001")
SPENT = "La cuenta ya había gastado {} de esos puntos: se quitó lo que quedaba."
KEPT = "No se pudieron quitar los puntos de ese pedido. Quítalos a mano en Clientes."


class TakeBackCase(WebhookCase):
    """A delivered order paid with a card that gave Ana 30 points."""

    def setUp(self):
        super().setUp()
        self.deliver(self.event(self.started()))
        self.order = PanelOrder.objects.get()
        self.order.status = "delivered"
        models.Model.save(self.order, update_fields=["status"])
        make_account(ANA, "Ana Ruiz", points=100)
        save_row(
            LoyaltyMovement(id=1, user_id=ANA, points=30, reason="earn", order_id=self.order.pk)
        )
        self.gateway.adjust_loyalty_points = self.adjust
        sign_in_as_panel_admin(self.client)

    def adjust(self, user_id, points, note, staff_ref):
        """What the SQL door does: one `adjust` row and the new balance."""
        number = LoyaltyMovement.objects.count() + 1
        row = LoyaltyMovement(id=number, user_id=user_id, points=points, reason="adjust", note=note)
        models.Model.save(row, force_insert=True)
        return self.balance(self.balance() + points)

    def balance(self, points=None):
        row = LoyaltyCustomer.objects.get(pk=ANA)
        if points is not None:
            row.points = points
            models.Model.save(row, update_fields=["points"])
        return row.points

    def adjustments(self):
        return list(LoyaltyMovement.objects.filter(reason="adjust").values_list("points", "note"))

    def refund(self):
        return self.client.post(
            reverse("orders:reembolsar"),
            {"order": str(self.order.pk), "reason": "Devolvió la carne"},
        )

    def said(self, response):
        return [str(message) for message in get_messages(response.wsgi_request)]


class TakeBackFromThePanelTests(TakeBackCase):
    def test_a_full_refund_takes_the_points_of_that_order(self):
        self.refund()

        self.assertEqual(self.balance(), 70)
        self.assertEqual(self.adjustments(), [(-30, f"Devolución del pedido {self.order.pk}")])
        self.assertEqual(PanelOrder.objects.get().status, "delivered")

    def test_what_was_already_spent_is_noted_and_nothing_goes_below_zero(self):
        self.balance(10)

        response = self.refund()

        self.assertEqual(self.balance(), 0)
        note = f"Devolución del pedido {self.order.pk} (20 ya gastados)"
        self.assertEqual(self.adjustments(), [(-10, note)])
        self.assertIn(SPENT.format(20), self.said(response))

    def test_with_nothing_left_nothing_moves_and_the_admin_is_told(self):
        self.balance(0)

        response = self.refund()

        self.assertEqual(self.balance(), 0)
        self.assertEqual(self.adjustments(), [])
        self.assertIn(SPENT.format(30), self.said(response))

    def test_when_the_points_cannot_be_taken_the_refund_stays_and_the_admin_is_told(self):
        self.gateway.adjust_loyalty_points = mock.Mock(side_effect=GatewayError("down"))

        with self.assertLogs("ventas.loyalty", "ERROR"):
            response = self.refund()

        self.assertEqual(self.balance(), 100)
        self.assertTrue(OrderRefund.objects.filter(status="succeeded").exists())
        self.assertIn(KEPT, self.said(response))

    def test_a_partial_refund_takes_no_points(self):
        refunds.refund_order(self.order.pk, "Faltó un corte", "admin", amount_minor=5000)

        self.assertEqual(self.balance(), 100)

    def test_the_second_part_that_completes_the_money_takes_them_once(self):
        refunds.refund_order(self.order.pk, "Mitad", "admin", amount_minor=15000)
        refunds.refund_order(self.order.pk, "La otra", "admin", amount_minor=15000)

        self.assertEqual(self.balance(), 70)
        self.assertEqual(len(self.adjustments()), 1)

    def test_an_order_that_gave_no_points_moves_nothing(self):
        models.Model.delete(LoyaltyMovement.objects.get(reason="earn"))

        self.refund()

        self.assertEqual((self.balance(), self.adjustments()), (100, []))


class TakeBackFromStripeTests(TakeBackCase):
    """Stripe left the refund pending: the signed webhook finishes it."""

    def setUp(self):
        super().setUp()
        self.provider.refund = lambda *args, **kwargs: {"id": "re_1", "status": "pending"}
        self.refund()

    def stripe_says(self, event_id):
        refund = {
            "id": "re_1",
            "object": "refund",
            "status": "succeeded",
            "amount": 30000,
            "payment_intent": "pi_test_1",
            "metadata": {"refund_id": "1"},
        }
        return self.deliver({"id": event_id, "type": "refund.updated", "data": {"object": refund}})

    def test_the_points_wait_for_the_money(self):
        self.assertEqual(self.balance(), 100)

        self.stripe_says("evt_1a")

        self.assertEqual(self.balance(), 70)

    def test_stripe_saying_it_twice_takes_them_once(self):
        self.stripe_says("evt_1a")
        self.stripe_says("evt_1b")

        self.assertEqual(self.balance(), 70)
        self.assertEqual(len(self.adjustments()), 1)

    def test_with_nothing_to_take_a_later_word_does_not_take_new_points(self):
        self.balance(0)
        self.stripe_says("evt_1a")
        self.balance(50)  # earned by another purchase

        self.stripe_says("evt_1b")

        self.assertEqual(self.balance(), 50)
