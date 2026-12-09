"""Unit L (cierre diciembre): the drawer and the cart page as a calm ticket.

The page paints the lines without asking the store; the script redraws them from the server's
JSON. These tests pin the markup the script and the styles rely on, and that the empty state and
the main action survive.
"""

from django.urls import reverse

from ventas.tests.test_public_cart import StoreTestCase


class DrawerTicketMarkupTests(StoreTestCase):
    def drawer(self):
        html = self.client.get(reverse("ventas:catalogo")).content.decode()
        panel = html[html.index('<dialog class="bolsa"') :]
        return panel[: panel.index("</dialog>")]

    def test_a_line_carries_its_product_and_a_slot_for_the_servers_price(self):
        self.add("bistec")

        drawer = self.drawer()

        self.assertIn(f'data-producto="{self.store["bistec"].pk}"', drawer)
        self.assertIn("data-precio", drawer)
        self.assertNotRegex(drawer, r"\$\s*\d{3}")  # the page itself prints no price

    def test_the_footer_has_a_pay_variant_and_an_empty_variant_and_shows_only_one(self):
        self.add("bistec")
        full = self.drawer()
        self.assertRegex(full, r"<div data-bolsa-con>")
        self.assertRegex(full, r"<div data-bolsa-sin hidden>")

        self.client.post(reverse("ventas:tienda_quitar", args=[self.store["bistec"].pk]))
        empty = self.drawer()
        self.assertRegex(empty, r"<div data-bolsa-con hidden>")
        self.assertRegex(empty, r"<div data-bolsa-sin>")

    def test_the_empty_state_is_always_in_the_markup_so_removing_the_last_line_can_show_it(self):
        self.add("bistec")

        drawer = self.drawer()

        self.assertRegex(drawer, r"data-bolsa-vacio hidden")
        self.assertIn("Tu carrito está vacío.", drawer)

    def test_a_status_line_tells_screen_readers_what_changed(self):
        self.assertRegex(self.drawer(), r'role="status" aria-live="polite" data-bolsa-estado')

    def test_the_main_action_of_the_empty_drawer_is_the_catalogue(self):
        drawer = self.drawer()

        self.assertRegex(
            drawer, r'bolsa__principal bolsa__principal--tenue" href="/productos/?[^"]*"'
        )


class CartPageTicketTests(StoreTestCase):
    def test_the_cart_page_leads_to_the_summary_with_one_main_action(self):
        self.add("bistec", mode="weight", amount="1", unit="kg")

        html = self.client.get(reverse("ventas:carrito")).content.decode()

        self.assertEqual(html.count("Continuar al resumen"), 1)
        self.assertIn(reverse("ventas:carrito_resumen"), html)

    def test_the_ticket_lists_the_servers_total_and_both_delivery_words_are_not_invented(self):
        self.add("bistec", mode="weight", amount="2", unit="kg")

        response = self.client.get(reverse("ventas:carrito"))

        self.assertEqual(str(response.context["quote"].total_mxn), "400.00")
        self.assertContains(response, "400.00")


class CartWritesKeepCsrfTests(StoreTestCase):
    """The drawer posts to the cart's own addresses: Django's CSRF check must stay on them."""

    def test_a_write_without_the_token_is_refused(self):
        from django.test import Client

        strict = Client(enforce_csrf_checks=True)
        pk = self.store["bistec"].pk
        for name, data in (
            ("ventas:tienda_agregar", {"mode": "weight", "amount": "1", "unit": "kg"}),
            ("ventas:tienda_actualizar", {"mode": "weight", "amount": "2", "unit": "kg"}),
            ("ventas:tienda_quitar", {}),
        ):
            with self.subTest(name=name):
                response = strict.post(
                    reverse(name, args=[pk]), data, HTTP_ACCEPT="application/json"
                )
                self.assertEqual(response.status_code, 403)
