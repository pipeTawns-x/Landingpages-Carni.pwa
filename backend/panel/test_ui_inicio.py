"""UI tests of the Inicio of the panel (/panel/, panel:inicio), round 2 of the redesign.

Rule 1 of the owner: an order exists only once it is paid, so the home never speaks of
"pending" orders. Where the data does not exist yet (the products that sell the least), the card
is drawn with example rows that say they are an example.
"""

import re

from django.urls import reverse

from panel.test_ui_tablero import make_order
from ventas.tests.support import SalesTestCase

KPIS = {
    "ventas_hoy": {"total": "450.00", "pedidos": 3},
    "pendientes": 2,
    "ticket_promedio_30d": "240.00",
    "margen_30d": {"monto": "220.00", "pct": "44.0"},
    "top5": [
        {"producto": "Arrachera", "ingreso": "1000.00", "kg": "10.000"},
        {"producto": "Bistec", "ingreso": "300.00", "kg": "3.000"},
    ],
    "serie_7d": [],
}


def section(html, heading_id):
    match = re.search(
        rf'<section[^>]*aria-labelledby="{heading_id}".*?</section>', html, flags=re.S
    )
    return match.group(0) if match else ""


class InicioUiTests(SalesTestCase):
    def setUp(self):
        super().setUp()
        self.gateway.kpis = KPIS

    def html(self):
        response = self.client.get(reverse("panel:inicio"))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_the_orders_tile_counts_paid_orders_to_prepare_not_pending_ones(self):
        html = self.html()

        self.assertIn("Por preparar", html)
        self.assertNotIn(">Pendientes<", html)

    def test_the_least_sold_products_have_their_own_card(self):
        card = section(self.html(), "menos-titulo")

        self.assertIn(">Lo que menos se vende</h2>", card)

    def test_without_least_sold_data_the_card_is_an_example_and_says_so(self):
        card = section(self.html(), "menos-titulo")

        self.assertIn("Ejemplo", card)
        self.assertIn("Datos de ejemplo", card)
        self.assertIn('data-example="true"', card)

    def test_the_best_sellers_card_stays_real_data(self):
        card = section(self.html(), "top-titulo")

        self.assertIn("Arrachera", card)
        self.assertNotIn("Ejemplo", card)

    def test_recent_orders_show_only_paid_ones_and_call_them_pagado(self):
        make_order("pending", name="Sin pagar")
        make_order("confirmed", name="Lucía")

        card = section(self.html(), "recientes-titulo")

        self.assertNotIn("Sin pagar", card)
        self.assertIn("Lucía", card)
        self.assertIn(">Pagado</span>", card)
        self.assertNotIn("Confirmado", card)
        self.assertNotIn("Pendiente", card)

    def test_the_home_still_has_no_script_or_inline_style(self):
        html = self.html()

        for forbidden in ("<script", "<style", " style=", " onclick=", "javascript:"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, html)
