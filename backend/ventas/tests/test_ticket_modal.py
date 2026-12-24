"""The ticket modal of an order («Ver ticket») and the detail page, after the Ferretería reference.

Eduardo, 2026-12-11: «el modal se ve mal. No se ve estético. De hecho, ni se ve» and «es una
categoría que puedes ver en el ticket de qué ticket es para un pedido en delivery o un pedido en
pickup».
"""

import re

from django.db import models
from django.urls import reverse

from ventas.tests.support import SalesTestCase
from ventas.tests.test_dashboard import make_order
from ventas.tests.test_tablero_isla import WithViteManifest

LINES = [
    {
        "product_id": 1,
        "product_name": "Rib Eye",
        "sale_mode": "weight",
        "quantity_kg": "1.500",
        "pieces": None,
        "unit_price": "549.00",
        "discount": "0",
        "subtotal": "823.50",
        "note": "",
    },
    {
        "product_id": 2,
        "product_name": "Chorizo",
        "sale_mode": "piece",
        "quantity_kg": "0.500",
        "pieces": 2,
        "unit_price": "120.00",
        "discount": "0",
        "subtotal": "1000.00",
        "note": "",
    },
]


def paid_order(**fields):
    order = make_order("confirmed", name="Mariana Cázares", total="1873.50", **fields)
    order.lines = LINES
    order.customer_phone = "4441234567"
    order.delivery_address = {"address": "Av. Carranza 100, Centro"}
    models.Model.save(order, update_fields=["lines", "customer_phone", "delivery_address"])
    return order


def dialog_of(html, order):
    match = re.search(rf'<dialog id="pedido-{order.pk}".*?</dialog>', html, re.DOTALL)
    assert match, "the order has no ticket dialog"
    return match.group(0)


class TicketModalTests(WithViteManifest, SalesTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("orders:board")

    def ticket(self, **fields):
        order = paid_order(**fields)
        return order, dialog_of(self.client.get(self.url).content.decode(), order)

    def test_it_is_a_native_dialog_with_the_readable_surface_classes(self):
        _, dialog = self.ticket()

        self.assertRegex(dialog, r'<dialog [^>]*class="[^"]*\bvidrio-modal\b')
        self.assertRegex(dialog, r'<dialog [^>]*class="[^"]*\bticket-dialog\b')
        self.assertIn("data-ticket-print", dialog.split(">", 1)[0])

    def test_the_header_has_the_number_the_status_chip_and_the_type_chip(self):
        order, dialog = self.ticket(delivery_type="delivery")

        self.assertIn(f"Pedido #{order.short_id}", dialog)
        self.assertRegex(dialog, r'data-chip="estado"[^>]*>\s*Pagado')
        self.assertRegex(dialog, r'data-chip="tipo"[^>]*>\s*Domicilio')

    def test_a_pickup_order_is_marked_recoger_en_tienda(self):
        _, dialog = self.ticket(delivery_type="pickup")

        self.assertRegex(dialog, r'data-chip="tipo"[^>]*>\s*Recoger en tienda')
        self.assertNotRegex(dialog, r'data-chip="tipo"[^>]*>\s*Domicilio')

    def test_the_client_and_delivery_blocks_carry_the_order_data(self):
        _, dialog = self.ticket(delivery_type="delivery")

        client = dialog.split("data-ticket-cliente", 1)[1].split("</section>", 1)[0]
        delivery = dialog.split("data-ticket-entrega", 1)[1].split("</section>", 1)[0]
        self.assertIn("Mariana Cázares", client)
        self.assertIn("4441234567", client)
        self.assertIn("Av. Carranza 100, Centro", delivery)
        self.assertIn("Domicilio", delivery)
        self.assertIn("Entrega estimada", delivery)

    def test_an_order_paid_online_shows_its_address_in_the_ticket_and_in_the_deliveries(self):
        # The counter writes the address under "address" and the online store under "text".
        order = paid_order(delivery_type="delivery")
        order.delivery_address = {"text": "Calle Reforma 45, Tequis"}
        models.Model.save(order, update_fields=["delivery_address"])

        html = self.client.get(self.url).content.decode()

        self.assertIn("Calle Reforma 45, Tequis", dialog_of(html, order))
        card = html.split(f'data-delivery-card="{order.pk}"', 1)[1].split("</li>", 1)[0]
        self.assertIn("Calle Reforma 45, Tequis", card)
        self.assertNotIn("Sin dirección registrada", card)

    def test_the_products_are_a_table_with_producto_cantidad_precio_importe(self):
        _, dialog = self.ticket()

        table = dialog.split("<table", 1)[1].split("</table>", 1)[0]
        for heading in ("Producto", "Cantidad", "Precio", "Importe"):
            self.assertRegex(table, rf'<th scope="col"[^>]*>{heading}</th>')
        self.assertIn("Rib Eye", table)
        self.assertIn("1.500 kg", table)
        self.assertIn("2 pz", table)
        self.assertIn("$823.50", table)

    def test_totals_are_subtotal_shipping_and_total_in_decimal(self):
        _, dialog = self.ticket(delivery_type="delivery")

        totals = dialog.split("data-ticket-totales", 1)[1].split("</dl>", 1)[0]
        # Lines add 1823.50; the order total 1873.50 holds a 50.00 shipping fee.
        self.assertRegex(totals, r"Subtotal.*?\$1,823\.50")
        self.assertRegex(totals, r"Envío.*?\$50\.00")
        self.assertRegex(totals, r"Total.*?\$1,873\.50")

    def test_a_pickup_order_shows_no_shipping_charge(self):
        order = paid_order(delivery_type="pickup")
        from django.db import models

        order.total_mxn = order.total_mxn - 50
        models.Model.save(order, update_fields=["total_mxn"])
        html = self.client.get(self.url).content.decode()

        totals = dialog_of(html, order).split("data-ticket-totales", 1)[1].split("</dl>", 1)[0]

        self.assertRegex(totals, r"Envío.*?Sin costo")
        self.assertRegex(totals, r"Total.*?\$1,823\.50")

    def test_it_has_print_and_close_buttons(self):
        _, dialog = self.ticket()

        self.assertRegex(
            dialog, r"<button[^>]*data-print-ticket[^>]*>\s*Imprimir ticket\s*</button>"
        )
        self.assertRegex(dialog, r"<button[^>]*data-cerrar[^>]*>\s*Cerrar\s*</button>")

    def test_the_board_loads_the_ticket_stylesheet_and_adds_no_script_tag(self):
        self.ticket()
        html = self.client.get(self.url).content.decode()

        # The behavior (backdrop click, print, focus back) ships in the island's own bundle.
        self.assertIn("panel/ticket.css", html)
        self.assertNotIn("panel/ticket.js", html)

    def test_the_refund_and_code_forms_stay_out_of_the_print(self):
        _, dialog = self.ticket()

        self.assertIn("data-refund", dialog)
        refund = dialog.split("data-refund", 1)[0].rsplit("<", 1)[1]
        self.assertIn("no-imprimir", refund + dialog.split("data-refund", 1)[1][:200])


class TicketCssTests(SalesTestCase):
    def test_the_print_stylesheet_prints_only_the_ticket(self):
        from pathlib import Path

        css = (Path(__file__).resolve().parents[2] / "static/panel/ticket.css").read_text()

        self.assertIn("@media print", css)
        self.assertIn("[data-ticket-print]", css.split("@media print", 1)[1])
        self.assertIn(".no-imprimir", css.split("@media print", 1)[1])


class DetailPageTests(SalesTestCase):
    def test_the_detail_page_shows_the_type_chip_and_the_totals(self):
        order = paid_order(delivery_type="delivery")

        html = self.client.get(reverse("ventas:pedido_detalle", args=[order.pk])).content.decode()

        self.assertRegex(html, r'data-chip="tipo"[^>]*>\s*Domicilio')
        self.assertRegex(html, r"Subtotal.*?\$1,823\.50")
        self.assertRegex(html, r"Envío.*?\$50\.00")
        self.assertRegex(html, r"data-print-ticket[^>]*>\s*Imprimir ticket")
        self.assertRegex(html, r'<script src="[^"]*panel/ticket\.js"')
