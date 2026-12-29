"""Which account a request belongs to (cuentas/identidad.py)."""

import uuid

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, TestCase

from cuentas.identidad import cuenta_de
from panel.access import PANEL_INVITE_SESSION_KEY

ANA = uuid.UUID("11111111-1111-4111-8111-111111111111")


class CuentaDeTests(TestCase):
    def ask(self, user, session=None, **data):
        request = RequestFactory().get("/", data)
        request.user = user
        request.session = session or {}
        return cuenta_de(request)

    def user(self, username, **fields):
        return get_user_model().objects.create(username=username, **fields)

    def test_the_account_is_the_one_that_signed_in(self):
        self.assertEqual(self.ask(self.user(str(ANA))), ANA)

    def test_what_the_address_says_changes_nothing(self):
        other = "22222222-2222-4222-8222-222222222222"
        self.assertEqual(self.ask(self.user(str(ANA)), cuenta=other, user_id=other), ANA)

    def test_a_visitor_a_closed_account_and_the_blue_admin_have_none(self):
        self.assertIsNone(self.ask(AnonymousUser()))
        self.assertIsNone(self.ask(self.user(str(ANA), is_active=False)))
        self.assertIsNone(self.ask(self.user("eduardo", is_superuser=True)))

    def test_a_review_invite_is_a_pass_and_not_an_account(self):
        self.assertIsNone(self.ask(self.user(str(ANA)), session={PANEL_INVITE_SESSION_KEY: 1}))
