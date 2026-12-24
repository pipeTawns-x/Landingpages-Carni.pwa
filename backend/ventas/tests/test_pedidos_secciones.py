"""Pedidos is one page with its sections in order: the numbers, the whole board, what waits for
stock, Entregas and Historial. Eduardo, 2026-12-22: «lo de entregas iba en pedidos. Una sección
abajo» of the board, and the board «que se vea completo».
"""

import re
from datetime import timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone

from inventory.stock_support import create_product
from ventas.tests.support import SalesTestCase
from ventas.tests.test_dashboard import make_order
from ventas.tests.test_segundo_lote import second_lot_order
from ventas.tests.test_tablero_isla import WithViteManifest


class PedidosPageTests(WithViteManifest, SalesTestCase):
    def html(self):
        return self.client.get(reverse("orders:board")).content.decode()

    def places(self, *marks):
        html = self.html()
        return [html.find(mark) for mark in marks]

    def test_the_sections_come_in_the_order_he_asked_for(self):
        cut = create_product("Diezmillo", stock=Decimal("0"), track_stock=True)
        second_lot_order(cut, "1.5")

        places = self.places(
            'class="vidrio franja-numeros"',
            'id="kanban"',
            'id="segundo-lote"',
            'id="entregas"',
            'id="historial"',
        )

        self.assertNotIn(-1, places)
        self.assertEqual(places, sorted(places))

    def test_the_block_of_what_waits_is_only_there_when_something_waits(self):
        make_order("confirmed")

        self.assertNotIn('id="segundo-lote"', self.html())

    def test_the_five_stages_are_on_the_page_with_a_short_name_for_the_phone(self):
        html = self.html()

        self.assertEqual(
            re.findall(r'data-kanban-col="([a-z_]+)"', html),
            ["confirmed", "preparing", "ready", "out_for_delivery", "delivered"],
        )
        self.assertEqual(
            re.findall(r'class="etapa__corto">([^<]+)<', html),
            ["Pagado", "Preparar", "Listo", "Camino", "Entregado"],
        )

    def test_the_strip_has_the_four_numbers_of_the_board(self):
        make_order("confirmed")
        strip = re.search(r'<section class="vidrio franja-numeros".*?</section>', self.html(), re.S)

        self.assertEqual(len(re.findall(r"<dt", strip.group(0))), 4)

    def test_the_ticket_button_of_a_card_opens_a_dialog_that_exists(self):
        order = make_order("confirmed")
        html = self.html()

        self.assertIn(f'commandfor="pedido-{order.pk}" command="show-modal"', html)
        self.assertRegex(html, rf'<dialog[^>]*id="pedido-{order.pk}"')

    def test_an_open_order_is_also_in_its_group_of_entregas(self):
        home = make_order("preparing", name="Ana", delivery_type="delivery")
        pickup = make_order("ready", name="Beto")
        make_order("delivered", name="Carla", created_at=timezone.now() - timedelta(days=1))
        html = self.html()

        groups = {
            kind: re.search(rf'data-deliveries="{kind}".*?</section>', html, re.S).group(0)
            for kind in ("delivery", "pickup")
        }
        self.assertIn(home.customer_name, groups["delivery"])
        self.assertNotIn(pickup.customer_name, groups["delivery"])
        self.assertIn(pickup.customer_name, groups["pickup"])
        self.assertNotIn("Carla", "".join(groups.values()))
