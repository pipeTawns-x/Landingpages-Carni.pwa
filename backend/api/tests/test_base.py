"""The window is closed by default: a view opens only what it says it opens."""

from django.conf import settings
from django.test import SimpleTestCase
from rest_framework.settings import api_settings


class ClosedByDefaultTests(SimpleTestCase):
    def test_a_view_that_says_nothing_asks_for_an_account(self):
        names = [one.__name__ for one in api_settings.DEFAULT_PERMISSION_CLASSES]
        self.assertEqual(names, ["IsAuthenticated"])

    def test_it_only_speaks_json(self):
        renderers = settings.REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"]
        self.assertEqual(renderers, ["rest_framework.renderers.JSONRenderer"])

    def test_an_unknown_address_is_a_404(self):
        self.assertEqual(self.client.get("/api/v1/no-existe/").status_code, 404)
