"""A purchase paid online belongs to the account that was signed in, and only to that one."""

import uuid
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse

from api.tests.test_cuenta import invite_session
from panel.access import PANEL_INVITE_SESSION_KEY
from ventas.tests.test_contract_carrito import CartContractCase
from ventas.tests.test_payments import FakeProvider, PaymentCase

ANA = uuid.UUID("00000000-0000-4000-8000-00000000a001")
CARLA = uuid.UUID("00000000-0000-4000-8000-00000000c001")
ORDER = {
    "customer_name": "Ana Montes",
    "customer_phone": "444 123 4567",
    "delivery_type": "pickup",
    "currency": "MXN",
}


class StoreCartAccountTests(CartContractCase):
    def setUp(self):
        super().setUp()
        self.provider = FakeProvider()

    def sign_in(self, account):
        self.client.force_login(get_user_model().objects.create(username=str(account)))

    def paid_by(self, **body):
        """Send the order form of the cart and return the account the checkout was opened with."""
        self.add()
        with (
            mock.patch("ventas.payments.gateway.get_provider", return_value=self.provider),
            override_settings(
                STRIPE_SECRET_KEY="test-stripe-key-not-real",
                STRIPE_WEBHOOK_SECRET="test-webhook-secret-not-real",
            ),
        ):
            response = self.client.post(reverse("ventas:tienda_pedido"), {**ORDER, **body})
        self.assertEqual(response.status_code, 303)
        return self.gateway.opened[-1]["user_id"]

    def test_with_the_account_open_the_purchase_is_of_that_account(self):
        self.sign_in(ANA)

        self.assertEqual(self.paid_by(), ANA)

    def test_a_guest_pays_without_an_account_as_before(self):
        self.assertIsNone(self.paid_by())

    def test_a_review_invite_of_the_panel_is_not_an_account(self):
        invite_session(self.client, self)

        self.assertIsNone(self.paid_by())

    def test_an_account_sent_in_the_body_is_ignored(self):
        sent = {"account": str(CARLA), "user_id": str(CARLA), "cuenta": str(CARLA)}

        self.assertIsNone(self.paid_by(**sent))
        self.sign_in(ANA)
        self.assertEqual(self.paid_by(**sent), ANA)


class CardCheckoutAccountTests(PaymentCase):
    """The other door of the same payment: `POST /pagos/checkout/`, in JSON."""

    def paid_by(self, **sent):
        response = self.checkout(self.body(**sent))
        self.assertEqual(response.status_code, 200, response.content)
        return self.gateway.opened[-1]["user_id"]

    def sign_in(self):
        self.client.force_login(get_user_model().objects.create(username=str(ANA)))

    def test_the_purchase_is_of_the_open_account_and_never_of_one_sent_in_the_body(self):
        sent = {"account": str(CARLA), "user_id": str(CARLA)}

        self.assertIsNone(self.paid_by())
        self.assertIsNone(self.paid_by(**sent))
        self.sign_in()
        self.assertEqual(self.paid_by(**sent), ANA)

    def test_a_review_invite_of_the_panel_is_not_an_account(self):
        self.sign_in()
        session = self.client.session
        session[PANEL_INVITE_SESSION_KEY] = 1
        session.save()

        self.assertIsNone(self.paid_by())
