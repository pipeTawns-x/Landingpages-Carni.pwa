"""«Panel administrativo» (the former «Pedidos»): one page with the kanban, the collaborators, the
second-lot monitor, the history of orders and purchases, and the slot of the agenda.

Eduardo, 2026-12-11: «no se va a llamar pedidos, va a ser panel administrativo» and «el historial
de pedidos recientes y el historial de pedidos ya entregados».
"""

import datetime
import re

from django.urls import reverse
from django.utils import timezone

from ventas.models import claim_order
from ventas.tests.support import SalesTestCase
from ventas.tests.test_dashboard import make_order
from ventas.tests.test_tablero_isla import WithViteManifest


def history_ids(html):
    """The order ids of the rows of the history, in the order they are drawn."""
    block = html.split('id="historial"', 1)[1].split('id="agenda"', 1)[0]
    return re.findall(r'data-historial-row="([0-9a-f-]+)"', block)


class PanelAdministrativoTestCase(WithViteManifest, SalesTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("orders:board")

    def get(self, query=""):
        response = self.client.get(self.url + query)
        self.assertEqual(response.status_code, 200)
        return response.content.decode()


class NameAndSectionsTests(PanelAdministrativoTestCase):
    def test_the_old_agenda_of_today_block_is_not_on_the_page(self):
        self.assertNotIn("Agenda de hoy", self.get())


class HistoryTests(PanelAdministrativoTestCase):
    def test_recent_orders_are_the_default_newest_first_and_skip_unpaid_ones(self):
        now = timezone.now()
        old = make_order("confirmed", name="Vieja", created_at=now - datetime.timedelta(hours=5))
        new = make_order("delivered", name="Nueva", created_at=now - datetime.timedelta(hours=1))
        unpaid = make_order("pending", name="Sin pagar")

        ids = history_ids(self.get())

        self.assertEqual(ids, [str(new.pk), str(old.pk)])
        self.assertNotIn(str(unpaid.pk), ids)

    def test_the_delivered_filter_keeps_only_delivered_orders(self):
        open_order = make_order("preparing", name="En curso")
        done = make_order("delivered", name="Listo")

        html = self.get("?historial=entregados")

        self.assertEqual(history_ids(html), [str(done.pk)])
        self.assertNotIn(str(open_order.pk), history_ids(html))
        self.assertRegex(html, r'aria-current="true"[^>]*>\s*Entregados')

    def test_the_type_filter_splits_domicilio_and_recoger(self):
        home = make_order("confirmed", name="Casa", delivery_type="delivery")
        shop = make_order("confirmed", name="Tienda", delivery_type="pickup")

        self.assertEqual(history_ids(self.get("?entrega=domicilio")), [str(home.pk)])
        self.assertEqual(history_ids(self.get("?entrega=recoger")), [str(shop.pk)])
        self.assertEqual(len(history_ids(self.get("?entrega=todos"))), 2)

    def test_both_filters_combine(self):
        make_order("delivered", name="A", delivery_type="pickup")
        wanted = make_order("delivered", name="B", delivery_type="delivery")
        make_order("confirmed", name="C", delivery_type="delivery")

        ids = history_ids(self.get("?historial=entregados&entrega=domicilio"))

        self.assertEqual(ids, [str(wanted.pk)])

    def test_invalid_values_fall_back_to_the_defaults(self):
        make_order("confirmed", name="Abierto", delivery_type="pickup")
        make_order("delivered", name="Cerrado", delivery_type="delivery")

        for query in ("?historial=hackeo&entrega=<script>", "?historial=&entrega=", "?entrega=x"):
            with self.subTest(query=query):
                self.assertEqual(len(history_ids(self.get(query))), 2)

    def test_it_shows_the_last_twenty(self):
        now = timezone.now()
        for n in range(25):
            make_order(
                "delivered", name=f"Cliente {n}", created_at=now - datetime.timedelta(minutes=n)
            )

        self.assertEqual(len(history_ids(self.get("?historial=entregados"))), 20)

    def test_a_row_shows_the_type_the_status_and_the_money_formatted(self):
        make_order("delivered", name="Mariana", total="1234.50", delivery_type="delivery")

        html = self.get()
        block = html.split('id="historial"', 1)[1].split('id="agenda"', 1)[0]

        self.assertIn("Mariana", block)
        self.assertIn("Domicilio", block)
        self.assertIn("Entregado", block)
        self.assertRegex(block, r'class="historial-importe[^"]*"[^>]*>\$1,234\.50')

    def test_a_row_links_to_the_detail_and_asks_for_the_ticket_modal(self):
        order = make_order("confirmed", name="Mariana")

        html = self.get()
        block = html.split('id="historial"', 1)[1].split('id="agenda"', 1)[0]
        detail = reverse("ventas:pedido_detalle", args=[order.pk])

        # Still a working link with no script; the script opens the card's dialog for it.
        self.assertIn(f'<a href="{detail}" data-ver-ticket="{order.pk}">', block)
        # One dialog per order on the page: the history adds none, so no id repeats.
        ids = re.findall(r'<dialog id="([^"]+)"', html)
        self.assertIn(f"pedido-{order.pk}", ids)
        self.assertEqual(len(ids), len(set(ids)))

    def test_the_filter_links_keep_the_other_filter_and_the_anchor(self):
        html = self.get("?entrega=domicilio")

        self.assertIn("historial=entregados&amp;entrega=domicilio#historial", html)

    def test_the_empty_history_says_so(self):
        self.assertIn("Aún no hay pedidos en este historial", self.get())


def claim(staff, name, *, minutes_ago=30):
    order = make_order("preparing", name=f"Pedido de {name}")
    claim_order(
        order.pk,
        staff,
        staff_name=name,
        lines_count=1,
        now=timezone.now() - datetime.timedelta(minutes=minutes_ago),
    )
    return order
