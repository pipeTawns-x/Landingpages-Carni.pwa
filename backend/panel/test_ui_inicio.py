"""UI tests of the Inicio of the panel (/panel/, panel:inicio), round 2 of the redesign.

Rule 1 of the owner: an order exists only once it is paid, so the home never speaks of
"pending" orders. A card is drawn only with real data: the products that sell the least have none
while nothing has been sold.
"""

import datetime
import re
from decimal import Decimal
from types import SimpleNamespace

from django.template.loader import render_to_string
from django.test import RequestFactory
from django.urls import resolve, reverse
from django.utils import timezone

from panel.test_ui_tablero import make_order
from ventas.tests.support import SalesTestCase, inline_code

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

    def test_the_open_orders_are_the_paid_ones_that_have_not_been_delivered(self):
        for status in ("pending", "confirmed", "preparing", "delivered", "cancelled"):
            make_order(status)

        card = section(self.html(), "curso-titulo")

        self.assertIn(">Pedidos en curso</h2>", card)
        self.assertIn(">2</span>", card)
        self.assertNotIn(">Pendientes<", card)

    def test_the_least_sold_products_have_their_own_card(self):
        least = [{"producto": "Pierna y Muslo", "ingreso": "400.00", "kg": "5.000"}]
        self.gateway.kpis = {**KPIS, "bottom5": least}

        card = section(self.html(), "menos-titulo")

        self.assertIn(">Lo que menos se vende</h2>", card)
        self.assertIn("Pierna y Muslo", card)
        self.assertIn("$400.00", card)

    def test_without_least_sold_data_there_is_no_card_and_no_invented_row(self):
        html = self.html()

        self.assertEqual(section(html, "menos-titulo"), "")
        self.assertNotIn("Datos de ejemplo", html)
        self.assertNotIn("data-example", html)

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

    def test_a_phone_gets_five_recent_orders_and_a_wide_screen_seven(self):
        for number in range(9):
            make_order("confirmed", name=f"Clienta {number}")

        rows = re.findall(r"<li([^>]*)>\s*<a", section(self.html(), "recientes-titulo"))

        self.assertEqual(rows, [""] * 5 + [' class="hidden xl:block"'] * 2)

    def test_the_home_still_has_no_inline_script_or_style(self):
        self.assertEqual(inline_code(self.html()), [])


class WeekBarHeightTests(SalesTestCase):
    """The day bars get their height class from the integer step (`day.bar_step`)."""

    def test_the_best_day_bar_is_full_height_and_an_empty_day_is_flat(self):
        self.gateway.kpis = {
            **KPIS,
            "serie_7d": [
                {"dia": "2026-11-22", "total": "0.00"},
                {"dia": "2026-11-23", "total": "450.00"},
            ],
        }

        html = self.client.get(reverse("panel:inicio")).content.decode()
        bars = re.findall(r'<span data-bar="height" data-step="(\d+)" class="([^"]*)"', html)

        self.assertEqual([step for step, _ in bars], ["0", "10"])
        self.assertIn("h-0", bars[0][1])
        self.assertIn("h-[100%]", bars[1][1])


class PaymentAlertsTests(SalesTestCase):
    """`payment_alerts`: a customer was charged and no order was born (CheckoutMismatch rows)."""

    def render(self, alerts):
        rows = [
            SimpleNamespace(
                reason="amount_mismatch",
                reason_label="El monto cobrado no coincide",
                amount=Decimal("400.00"),
                currency="mxn",
                customer_name="Lucía Hernández",
                customer_phone="4441234567",
                payment_intent_id="pi_fixture_123",
                created_at=timezone.make_aware(datetime.datetime(2026, 11, 28, 9, 15)),
            )
        ][:alerts]
        request = RequestFactory().get(reverse("panel:inicio"))
        request.resolver_match = resolve(reverse("panel:inicio"))
        request.user = None
        context = {"metrics": None, "recent": [], "inicio": None, "payment_alerts": rows}
        return render_to_string("ventas/inicio.html", context, request=request)

    def test_a_charge_without_order_shows_an_alert_with_its_amounts(self):
        html = self.render(alerts=1)

        alert = re.search(
            r'<section[^>]*aria-labelledby="cobros-titulo".*?</section>', html, flags=re.S
        )
        self.assertIsNotNone(alert)
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", alert.group(0)))
        self.assertIn("Cobros sin pedido", text)
        self.assertIn("El monto cobrado no coincide", text)
        self.assertIn("Cobrado: $400.00 MXN", text)
        self.assertNotIn("esperado", text)
        self.assertIn("Lucía Hernández", text)
        self.assertIn("4441234567", text)
        self.assertIn("pi_fixture_123", text)
        self.assertIn('role="alert"', alert.group(0))

    def test_without_alerts_there_is_no_card(self):
        self.assertNotIn("cobros-titulo", self.render(alerts=0))
