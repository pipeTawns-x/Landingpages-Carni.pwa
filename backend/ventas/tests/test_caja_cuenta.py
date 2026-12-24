"""`ventas:caja_cuenta` (the cashier looks a web account up by phone) and the confirmed credit of
`ventas:caja_cobrar` (R12, decision 7.2: only a cashier-confirmed match credits an account)."""

import json
from unittest import mock

from django.test import Client
from django.urls import reverse

from panel.tests import sign_in_as_panel_admin
from ventas.models import PhonePoints
from ventas.puntos_telefono import AccountMatch, sign_account_match
from ventas.tests.support import SalesTestCase
from ventas.tests.test_buscar_cuenta_telefono import ACCOUNT, OTHER
from ventas.tests.test_mostrador_caja import ORDER, PHONE, post_json
from ventas.tests.test_puntos_telefono import seed_program

LOOKUP = "ventas.puntos_telefono.find_account_by_phone"
VIEW_LOOKUP = "ventas.views.mostrador.find_account_by_phone"
MATCH = AccountMatch(ACCOUNT, "Ma*** C.")


class LookupEndpointTests(SalesTestCase):
    def lookup(self, phone, client=None):
        return post_json(client or self.client, "ventas:caja_cuenta", {"phone": phone})

    def test_a_match_answers_the_masked_name_and_a_token_never_the_id_or_the_full_name(self):
        with mock.patch(VIEW_LOOKUP, return_value=MATCH):
            response = self.lookup("444 123 4567")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(set(data), {"found", "masked_name", "token"})
        self.assertTrue(data["found"])
        self.assertEqual(data["masked_name"], "Ma*** C.")
        self.assertNotIn(str(ACCOUNT), response.content.decode())

    def test_no_match_answers_found_false(self):
        with mock.patch(VIEW_LOOKUP, return_value=None):
            response = self.lookup(PHONE)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"found": False})

    def test_an_invalid_phone_answers_422(self):
        with mock.patch(VIEW_LOOKUP) as lookup:
            response = self.lookup("123")

        self.assertEqual(response.status_code, 422)
        self.assertIn("phone", response.json()["errors"])
        lookup.assert_not_called()

    def test_it_needs_a_panel_session_and_post(self):
        with mock.patch(VIEW_LOOKUP, return_value=MATCH):
            anonymous = self.lookup(PHONE, client=Client())
            get = self.client.get(reverse("ventas:caja_cuenta"))

        self.assertEqual(anonymous.status_code, 302)
        self.assertEqual(get.status_code, 405)

    def test_csrf_is_enforced(self):
        client = Client(enforce_csrf_checks=True)
        sign_in_as_panel_admin(client)
        response = client.post(
            reverse("ventas:caja_cuenta"),
            data=json.dumps({"phone": PHONE}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)


class ConfirmedChargeTests(SalesTestCase):
    def charge(self, **extra):
        line = {
            "product_id": self.store["bistec"].pk,
            "mode": "weight",
            "amount": "500",
            "unit": "g",
            "thickness_in": None,
            "note": "",
        }
        payload = {
            "lines": [line],
            **ORDER,
            "wants_points": True,
            "customer_phone": PHONE,
            **extra,
        }
        return post_json(self.client, "ventas:caja_cobrar", payload)

    def confirmed(self, token=None, **extra):
        token = token if token is not None else sign_account_match(PHONE, ACCOUNT)
        return self.charge(account_token=token, account_confirmed=True, **extra)

    def setUp(self):
        super().setUp()
        seed_program()
        self.door = self.gateway.adjust_loyalty_points = mock.MagicMock()

    def assertWaitsOnThePhone(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["points"]["outcome"], "awarded_to_phone")
        self.door.assert_not_called()
        self.assertEqual(PhonePoints.objects.get().status, PhonePoints.Status.PENDING)

    def test_a_confirmed_match_credits_the_account(self):
        with mock.patch(LOOKUP, return_value=MATCH):
            response = self.confirmed()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["points"]["outcome"], "credited_to_account")
        self.door.assert_called_once()
        self.assertEqual(self.door.call_args.args[0], ACCOUNT)
        self.assertEqual(PhonePoints.objects.get().account_id, ACCOUNT)

    def test_an_unconfirmed_match_never_credits_even_with_a_valid_token(self):
        token = sign_account_match(PHONE, ACCOUNT)
        with mock.patch(LOOKUP, return_value=MATCH):
            for extra in (
                {"account_token": token},
                {"account_token": token, "account_confirmed": False},
                {"account_token": token, "account_confirmed": "true"},
                {"account_confirmed": True},
            ):
                PhonePoints.objects.all().delete()
                self.gateway.orders.clear()
                self.assertWaitsOnThePhone(self.charge(**extra))

    def test_a_tampered_token_waits_on_the_phone(self):
        with mock.patch(LOOKUP, return_value=MATCH):
            token = sign_account_match(PHONE, ACCOUNT)[:-2] + "xx"
            self.assertWaitsOnThePhone(self.confirmed(token))

    def test_an_expired_token_waits_on_the_phone(self):
        token = sign_account_match(PHONE, ACCOUNT)
        with (
            mock.patch(LOOKUP, return_value=MATCH),
            mock.patch("ventas.puntos_telefono.MATCH_MAX_AGE", -1),
        ):
            self.assertWaitsOnThePhone(self.confirmed(token))

    def test_a_token_for_another_phone_waits_on_the_phone(self):
        token = sign_account_match("4449876543", ACCOUNT)
        with mock.patch(LOOKUP, return_value=MATCH):
            self.assertWaitsOnThePhone(self.confirmed(token))

    def test_a_match_that_changed_between_lookup_and_charge_waits_on_the_phone(self):
        token = sign_account_match(PHONE, ACCOUNT)
        with mock.patch(LOOKUP, return_value=AccountMatch(OTHER, "Lu*** P.")):
            self.assertWaitsOnThePhone(self.confirmed(token))

    def test_no_match_at_charge_time_waits_on_the_phone(self):
        with mock.patch(LOOKUP, return_value=None):
            self.assertWaitsOnThePhone(self.confirmed())

    def test_a_confirmed_charge_with_the_toggle_off_awards_nothing(self):
        with mock.patch(LOOKUP, return_value=MATCH):
            response = self.confirmed(wants_points=False)

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("points", response.json())
        self.assertFalse(PhonePoints.objects.exists())
