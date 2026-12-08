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


class DespedidaDonCarlosTests(TestCase):
    """Don Carlos closes the shop with a shutter; the farewell is not a checkmark."""

    def html(self):
        return self.client.get(reverse("ventas:despedida")).content.decode()

    def test_don_carlos_and_the_shutter_are_on_the_page_and_there_is_no_checkmark(self):
        html = self.html()

        self.assertIn("despedida__carlos", html)
        self.assertIn("despedida__cortina", html)
        self.assertRegex(
            html, r'<img [^>]*width="640" height="640"[^>]*alt="Don Carlos[^"]*cortina'
        )
        for tick in ("\u2713", "\u2714", "&check;", "checkmark", "i-check"):
            self.assertNotIn(tick, html)

    def test_the_sign_out_flow_is_untouched(self):
        html = self.html()

        self.assertIn('http-equiv="refresh"', html)
        self.assertIn("url=/acceso/?salir=1", html)
        self.assertIn('href="/acceso/?salir=1"', html)
