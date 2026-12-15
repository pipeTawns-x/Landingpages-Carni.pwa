"""Who gets into the sign-up: the panel admin, and nobody else, whatever the method."""

import uuid

from django.contrib.auth import get_user_model
from django.urls import get_resolver, reverse

from clientes.models import Cliente
from clientes.tests.support import CounterTestCase
from panel.tests import hand_off, insert_profile, routes

PANEL_ROUTES = {
    "panel/clientes/alta/": ("clientes:alta", {}, "post"),
    "panel/clientes/<int:pk>/invitacion/": ("clientes:invitacion", {"pk": 1}, "get"),
}
FORM = {"nombre": "Ana", "whatsapp": "4441234567", "aviso": "on"}


def clientes_routes():
    # /panel/clientes/ itself, the list, is a page of the panel app and has its own tests.
    return {
        path: callback
        for path, callback in routes(get_resolver().url_patterns)
        if path.startswith("panel/clientes/") and path != "panel/clientes/"
    }


class PanelClientesAccessTests(CounterTestCase):
    def call(self, name, kwargs, method):
        url = reverse(name, kwargs=kwargs)
        return self.client.post(url, FORM) if method == "post" else self.client.get(url)

    def assert_sent_to_the_bridge(self):
        for path, (name, kwargs, method) in PANEL_ROUTES.items():
            for verb in (method, "get", "post"):
                with self.subTest(route=path, verb=verb):
                    url = reverse(name, kwargs=kwargs)
                    response = getattr(self.client, verb)(url, FORM if verb == "post" else None)

                    self.assertRedirects(
                        response, reverse("panel:acceso"), fetch_redirect_response=False
                    )
        self.assertEqual(Cliente.objects.count(), 0)

    def test_the_table_covers_every_route_of_panel_clientes(self):
        self.assertEqual(set(clientes_routes()), set(PANEL_ROUTES))

    def test_every_route_is_guarded(self):
        for path, callback in clientes_routes().items():
            with self.subTest(route=path):
                self.assertTrue(getattr(callback, "panel_admin_required", False))

    def test_a_visitor_without_a_panel_session_is_sent_to_the_bridge(self):
        self.client.logout()

        self.assert_sent_to_the_bridge()

    def test_a_signed_in_user_without_a_panel_role_is_sent_there_too(self):
        self.client.logout()
        self.client.force_login(get_user_model().objects.create_user("a-customer"))

        self.assert_sent_to_the_bridge()

    def test_a_customer_session_cannot_open_the_panel(self):
        self.client.logout()
        customer_id = uuid.uuid4()
        insert_profile(customer_id, "customer")

        self.assertEqual(hand_off(self.client, customer_id).status_code, 403)
        self.assert_sent_to_the_bridge()

    def test_the_guard_comes_before_the_method_check(self):
        self.client.logout()

        response = self.client.put(reverse("clientes:alta"))

        self.assertRedirects(response, reverse("panel:acceso"), fetch_redirect_response=False)

    def test_a_panel_admin_gets_in(self):
        self.assertEqual(self.client.get(reverse("clientes:alta")).status_code, 200)
        cliente = self.register()
        self.assertEqual(
            self.client.get(reverse("clientes:invitacion", args=[cliente.pk])).status_code, 200
        )
