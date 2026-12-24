"""Clientes is for the staff only, and a page of the panel never carries a whole phone.

The affiliate plan it shows is in test_clientes_plan, its forms in test_clientes_lealtad.
"""

from django.test import TestCase
from django.urls import reverse

from panel import clientes as clientes_data
from panel.tests import sign_in_as_panel_admin


class ClientesListTests(TestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)
        self.url = reverse("panel:clientes")

    def test_staff_only(self):
        self.client.logout()
        self.client.cookies.clear()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 302)

    def test_masking_helpers(self):
        self.assertEqual(clientes_data.mask_phone("4441114321"), "···4321")
        self.assertEqual(clientes_data.mask_phone(""), "")


class ClientesDetailTests(TestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)
        self.url = reverse("panel:clientes")

    def test_a_post_is_refused(self):
        self.assertEqual(self.client.post(self.url).status_code, 405)
