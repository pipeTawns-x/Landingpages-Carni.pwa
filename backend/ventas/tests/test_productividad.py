"""Trabajadores: who dispatches, how long an order takes and why the rest are stuck."""

import datetime
import re
import uuid
from types import SimpleNamespace

from django.urls import reverse
from django.utils import timezone

from cuentas import equipo, turnos
from ventas import productividad
from ventas.models import claim_order
from ventas.tests.support import SalesTestCase, take
from ventas.tests.test_dashboard import make_order


class ProductivityTests(SalesTestCase):
    def html(self, **params):
        response = self.client.get(reverse("panel:trabajadores"), params)
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def lines(self, html):
        """Each person of the ranking: (name, share)."""
        return [
            (
                re.search(r">([^<>]+)</span>\s*<span[^>]*>\d+ pedido", row)[1],
                re.search(r"(\d+) %", row)[1],
            )
            for row in re.findall(r"<li[^>]*data-rank-row.*?</ul>", html, re.S)
        ]

    def test_who_took_more_orders_goes_first_with_their_share(self):
        for staff, name, times in (("a", "Beto", 1), ("b", "Carmen", 3)):
            for _ in range(times):
                # Right now: an hour ago is still yesterday when the tests run after midnight.
                take(staff, name, hours_ago=0, minutes=0)

        self.assertEqual(self.lines(self.html()), [("Carmen", "75"), ("Beto", "25")])

    def test_the_period_goes_from_today_to_thirty_days(self):
        take("a", "Beto", hours_ago=24 * 3)

        self.assertEqual(self.lines(self.html()), [])
        self.assertIn("Aún nadie ha despachado pedidos", self.html())
        self.assertEqual(self.lines(self.html(ventana="7d")), [("Beto", "100")])
        self.assertEqual(self.lines(self.html(ventana="nada")), [])

    def test_an_order_that_waits_too_long_is_late_and_has_a_reason(self):
        order = make_order("preparing", created_at=timezone.now() - datetime.timedelta(days=2))
        claim_order(order.pk, "a", staff_name="Beto", lines_count=1, kilos=1)
        html = self.html()

        self.assertRegex(html, r"numero__valor--alerta\">1</dd>")
        self.assertIn("data-reason=", html)

    def test_each_reason_speaks_of_one_order_or_of_several(self):
        def order(status, holder=None):
            person = SimpleNamespace(staff_name=holder) if holder else None
            return SimpleNamespace(
                status=status,
                assignee=person,
                is_late=True,
                folio="1",
                created_at=timezone.now(),
            )

        def details(count):
            orders = [order("preparing", "Ana"), order("ready", "Ana")] * count
            return [row["detail"] for row in productividad.stuck_reasons(orders, count)]

        self.assertEqual(
            details(1),
            [
                "Pasó más tiempo del que promete la tienda.",
                "Está preparado y sigue esperando al cliente o al repartidor.",
                "Se vendió sin stock. Está en Pedidos, en «Esperan mercancía».",
            ],
        )
        self.assertEqual(
            details(2),
            [
                "Pasaron más tiempo del que promete la tienda.",
                "Están preparados y siguen esperando al cliente o al repartidor.",
                "Se vendieron sin stock. Están en Pedidos, en «Esperan mercancía».",
            ],
        )

    def test_a_paid_order_without_hands_says_what_it_waits_for(self):
        make_order("confirmed")

        self.assertIn("1 pedido pagado espera su turno", self.html())
        self.assertIn("Nadie de los que preparan está conectado.", self.html())
        beto = equipo.agregar(uuid.uuid4(), "Beto")
        turnos.anotar_llegada(beto)
        self.assertIn("Le toca al primero que se desocupe.", self.html())
        turnos.poner_modo(False, "duena")
        self.assertIn("Nadie ha tomado 1 pedido pagado", self.html())

    def test_when_every_order_moves_it_says_so(self):
        make_order("delivered")

        self.assertIn("Ningún pedido está detenido", self.html())

    def test_a_visitor_is_sent_to_the_way_in(self):
        self.client.logout()

        self.assertRedirects(
            self.client.get(reverse("panel:trabajadores")),
            reverse("panel:acceso"),
            fetch_redirect_response=False,
        )
