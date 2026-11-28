"""Lealtad, Asistente, Agenda and Productividad: guarded panel pages, never "en desarrollo"."""

from django.test import TestCase
from django.urls import reverse

from panel.tests import sign_in_as_panel_admin

SECTIONS = {
    "panel:lealtad": ("/panel/lealtad/", "panel/lealtad.html"),
    "panel:asistente": ("/panel/asistente/", "panel/asistente.html"),
    "panel:agenda": ("/panel/agenda/", "panel/agenda.html"),
    "panel:productividad": ("/panel/productividad/", "panel/productividad.html"),
}


class NewSectionsTests(TestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)

    def test_each_section_renders_its_own_page(self):
        for name, (path, template) in SECTIONS.items():
            with self.subTest(name=name):
                self.assertEqual(reverse(name), path)
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, template)
                self.assertTemplateNotUsed(response, "panel/proximamente.html")

    def test_each_section_is_read_only_and_closed_to_customers(self):
        for name, (path, _) in SECTIONS.items():
            with self.subTest(name=name):
                self.assertEqual(self.client.post(path).status_code, 405)
                anonymous = self.client_class().get(path)
                self.assertRedirects(
                    anonymous, reverse("panel:acceso"), fetch_redirect_response=False
                )
