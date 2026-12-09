"""Point 3 of the 2026-12-01 prompt (Engram #3603): the cart drawer shows what the SERVER quotes.

The drawer used to say «Lo calcula la carnicería». It now draws each line with its price and the
total, and every number comes from the one quote of the store (`checkout_total.quote_order`),
never from the browser. The JSON of a cart read (`GET /carrito/` with `Accept: application/json`)
and of every cart write carries them, and a line can be edited in place (mode, amount, unit).
"""

import json
from decimal import Decimal
from unittest import mock

from django.urls import reverse

from ventas import services
from ventas.tests.test_public_cart import StoreTestCase

JSON = {"HTTP_ACCEPT": "application/json"}


class BagPayloadTests(StoreTestCase):
    def read(self, **query):
        return self.client.get(reverse("ventas:carrito"), query, **JSON)

    def test_reading_the_cart_as_json_prices_each_line_and_the_total_on_the_server(self):
        self.add("bistec", mode="weight", amount="2", unit="kg", note="Sin grasa")
        self.add("camiseta", mode="pieces", amount="2")

        response = self.read()

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["total_lineas"], 2)
        self.assertEqual([line["precio"] for line in body["lineas"]], ["400.00", "500.00"])
        self.assertEqual(body["total"], "900.00")

    def test_a_price_in_the_address_is_ignored(self):
        self.add("bistec", mode="weight", amount="1", unit="kg")

        body = self.read(total="1", precio="1", price="1").json()

        self.assertEqual(body["total"], "200.00")
        self.assertEqual(body["lineas"][0]["precio"], "200.00")

    def test_each_line_carries_what_the_editor_needs_and_its_two_addresses(self):
        self.add("bistec", mode="weight", amount="2", unit="kg", note="Sin grasa")
        pk = self.store["bistec"].pk

        line = self.read().json()["lineas"][0]

        self.assertEqual((line["modo"], line["monto"], line["unidad"]), ("weight", "2", "kg"))
        self.assertEqual(line["nota"], "Sin grasa")
        self.assertIn("weight", [mode["valor"] for mode in line["modos"]])
        self.assertEqual(line["actualizar"], reverse("ventas:tienda_actualizar", args=[pk]))
        self.assertEqual(line["quitar"], reverse("ventas:tienda_quitar", args=[pk]))

    def test_the_answer_of_a_write_is_priced_too_so_the_drawer_needs_no_second_trip(self):
        response = self.client.post(
            reverse("ventas:tienda_agregar", args=[self.store["bistec"].pk]),
            {"mode": "weight", "amount": "1.5", "unit": "kg"},
            **JSON,
        )

        carrito = response.json()["carrito"]
        self.assertEqual(carrito["total"], "300.00")
        self.assertEqual(carrito["lineas"][0]["precio"], "300.00")

    def test_editing_a_line_answers_with_the_new_price(self):
        self.add("bistec", mode="weight", amount="1", unit="kg")
        pk = self.store["bistec"].pk

        response = self.client.post(
            reverse("ventas:tienda_actualizar", args=[pk]),
            {"mode": "weight", "amount": "3", "unit": "kg"},
            **JSON,
        )

        self.assertEqual(response.json()["carrito"]["total"], "600.00")

    def test_a_line_the_store_refuses_blocks_no_price_for_the_page(self):
        self.add("bistec")
        with mock.patch(
            "ventas.checkout_total.quote_order", side_effect=services.GatewayUnavailable()
        ):
            response = self.read()

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIsNone(body["total"])
        self.assertIsNone(body["lineas"][0]["precio"])
        self.assertEqual(body["total_lineas"], 1)

    def test_an_empty_cart_has_no_total_and_asks_the_store_nothing(self):
        body = self.read().json()

        self.assertEqual(body["lineas"], [])
        self.assertIsNone(body["total"])
        self.assertEqual(self.gateway.quotes, [])

    def test_reading_as_a_page_still_paints_the_cart_page(self):
        self.add()

        response = self.client.get(reverse("ventas:carrito"))

        self.assertContains(response, "Tu carrito")
        self.assertNotIn("application/json", response["Content-Type"])

    def test_the_total_is_the_sum_the_cart_page_shows(self):
        self.add("bistec", mode="weight", amount="2", unit="kg")
        self.add("camiseta", mode="pieces", amount="2")

        page_total = self.client.get(reverse("ventas:carrito")).context["quote"].total_mxn

        self.assertEqual(Decimal(self.read().json()["total"]), page_total)

    def test_the_json_is_serialisable_and_has_no_key_a_browser_could_send_back_as_a_price(self):
        self.add()

        body = self.read().json()

        json.dumps(body)
        self.assertNotIn("price", body["lineas"][0])


class DrawerMarkupTests(StoreTestCase):
    def drawer(self):
        html = self.client.get(reverse("ventas:catalogo")).content.decode()
        return html[html.index('<dialog class="bolsa"') :]

    def test_the_main_action_is_pagar_and_goes_to_the_summary(self):
        self.add()

        drawer = self.drawer()

        self.assertRegex(
            drawer, r'class="bolsa__principal" href="/carrito/resumen/"[^>]*>\s*Pagar\s*<'
        )

    def test_the_drawer_knows_where_to_read_the_cart_from_and_never_opens_by_itself(self):
        drawer = self.drawer()

        self.assertIn(f'data-url-bolsa="{reverse("ventas:carrito")}"', drawer)
        self.assertNotRegex(drawer, r"<dialog[^>]* open[ >]")
