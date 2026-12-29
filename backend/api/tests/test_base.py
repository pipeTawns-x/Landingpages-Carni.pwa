"""The window is closed by default: a view opens only what it says it opens."""

import uuid

from django.conf import settings
from django.test import SimpleTestCase, TestCase
from rest_framework.settings import api_settings

from api.tests.test_cuenta import ANA, make_account, with_key


class ClosedByDefaultTests(SimpleTestCase):
    def test_a_view_that_says_nothing_asks_for_an_account(self):
        names = [one.__name__ for one in api_settings.DEFAULT_PERMISSION_CLASSES]
        self.assertEqual(names, ["IsAuthenticated"])

    def test_it_only_speaks_json(self):
        renderers = settings.REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"]
        self.assertEqual(renderers, ["rest_framework.renderers.JSONRenderer"])

    def test_an_unknown_address_is_a_404(self):
        self.assertEqual(self.client.get("/api/v1/no-existe/").status_code, 404)


class NotThereTests(TestCase):
    """The window of the account shows this text to the customer."""

    def test_what_is_not_there_is_said_in_spanish_and_without_the_name_of_a_table(self):
        make_account(ANA, "Ana Ruiz")
        client = with_key(ANA)
        for address in (
            "/api/v1/productos/999999/",
            f"/api/v1/cuenta/compras/{uuid.uuid4()}/",
            "/api/v1/cuenta/direcciones/999999/",
        ):
            with self.subTest(address=address):
                answer = client.get(address)

                self.assertEqual(answer.status_code, 404)
                self.assertEqual(answer.json(), {"detail": "No lo encontramos."})
