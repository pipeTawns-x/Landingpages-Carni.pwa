"""The goodbye page after closing a session: Don Carlos lowers the shutter (CSS only)."""

from django.test import TestCase
from django.urls import reverse


class DespedidaTests(TestCase):
    def test_the_goodbye_page_is_css_only_and_goes_on_to_the_store_sign_out(self):
        response = self.client.get(reverse("ventas:despedida"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "ventas/tienda/despedida.html")
        html = response.content.decode()
        self.assertNotIn("<script", html)
        self.assertIn("url=/acceso/?salir=1", html)
        self.assertIn("no-cache", response.get("Cache-Control", ""))

    def test_only_a_read_is_allowed(self):
        self.assertEqual(self.client.post(reverse("ventas:despedida")).status_code, 405)
