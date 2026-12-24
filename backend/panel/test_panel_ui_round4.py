"""Round 4 (design finish review): the board, the price control of the product form and Entregas.

Board: lateness must stand out, so card borders are neutral and only a late card changes its
background and keeps the "Atrasado" pill; the four tiles that repeated the column counts become a
summary (open, late, today, average time in stage) whose values come from the server; the lateness
rule is a compact help text; each card has one solid action and "Ver ticket" is a text link.
Product form: one price and one unit control, converted prices inline, "Confirmar cambio" beside
the save button. Entregas: cards on the left and a summary rail on the right.
Only classes of the committed stylesheet are used (Docker, so no Tailwind rebuild, is paused).
"""

import re

from django.template.loader import render_to_string
from django.test import RequestFactory
from django.urls import resolve, reverse

from inventory.test_sizes import SizesCase
from panel.test_ui_tablero import make_order
from ventas.tests.support import SalesTestCase, without_board_island, without_scene_script
from ventas.views.comun import with_labels


def squash(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def render(template, route, context):
    request = RequestFactory().get(reverse(route))
    request.resolver_match = resolve(reverse(route))
    request.user = None
    return render_to_string(template, context, request=request)


def board(orders=(), status="preparing", **extra):
    column = {"status": status, "label": "En preparación", "orders": list(orders)}
    return render("ventas/tablero.html", "orders:board", {"columns": [column], **extra})


def live(html):
    """The page without the labeled example that closes the board."""
    return html.split("<details data-example-lot")[0]


class BoardCalmBordersTests(SalesTestCase):
    def card_open_tag(self, html):
        return re.search(r"<li data-order-card[^>]*>", html).group(0)

    def late_order(self, late, **fields):
        order = with_labels(make_order("preparing", name="Beto"))
        order.is_late = late
        for key, value in fields.items():
            setattr(order, key, value)
        return order

    def test_a_late_card_keeps_its_atrasado_pill_and_a_calm_one_has_none(self):
        late = live(board([self.late_order(True)], late_after_hours=4))
        calm = live(board([self.late_order(False)], late_after_hours=4))

        self.assertIn(">Atrasado</span>", late)
        self.assertNotIn("Atrasado", calm)

    def test_the_second_lot_card_is_told_by_its_pill_not_by_its_border(self):
        html = live(board([self.late_order(False, second_batch=True)], late_after_hours=4))

        self.assertIn(">Segundo lote</span>", html)


class BoardSummaryTests(SalesTestCase):
    def summary(self, **extra):
        html = live(board(late_after_hours=4, **extra))
        found = re.search(r"<dl[^>]*data-board-summary.*?</dl>", html, re.S)
        return squash(found.group(0)) if found else ""

    def test_the_tiles_that_repeated_the_column_counts_are_gone(self):
        text = self.summary(open_count=5, late_count=2, today_count=9, avg_stage_label="35 minutos")

        for column in ("Pagado", "En preparación", "Listo", "Entregado"):
            self.assertNotIn(column, text)

    def test_a_missing_average_is_not_drawn_as_a_number(self):
        self.assertNotIn("Tiempo medio", self.summary(open_count=0, avg_stage_label=None))

    def test_the_late_banner_row_is_gone(self):
        self.assertNotIn("data-late-banner", live(board(late_count=3, late_after_hours=4)))


class BoardActionsTests(SalesTestCase):
    def card(self, status="confirmed"):
        order = with_labels(make_order(status, name="Lucía"))
        column_label = {"confirmed": "Pagado", "preparing": "En preparación", "ready": "Listo"}
        html = board([order], status=status, late_after_hours=4)
        return html, column_label[status]

    def test_ver_ticket_keeps_opening_the_modal_without_script(self):
        html, _ = self.card()

        self.assertRegex(html, r'commandfor="pedido-[^"]+" command="show-modal"')
        self.assertNotIn("<script", without_scene_script(without_board_island(html)))


class PriceControlTests(SizesCase):
    def page(self):
        response = self.client.get(reverse("inventory:update", args=[self.product.pk]))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def control(self):
        found = re.search(
            r"<div[^>]*data-price-control.*?<!-- /price-control -->", self.page(), re.S
        )
        return found.group(0) if found else ""

    def test_the_confusing_pair_of_labels_is_gone(self):
        html = self.page()

        self.assertNotIn("Estoy escribiendo el precio", html)
        self.assertNotIn("El precio es", html)

    def test_one_control_holds_the_price_and_its_unit(self):
        control = self.control()

        self.assertIn('name="price_per_kg"', control)
        self.assertIn('name="price_unit"', control)

    def test_the_converted_prices_sit_inside_the_control(self):
        control = squash(self.control())

        self.assertIn("$779.00 por kg", control)
        self.assertIn("por libra", control)
        self.assertIn("por 100 g", control)

    def test_writing_the_price_per_pound_or_100_g_is_still_possible_but_tucked_away(self):
        control = self.control()
        tucked = re.search(r"<details[^>]*>(.*?)</details>", control, re.S)

        self.assertIsNotNone(tucked)
        self.assertIn('name="price_entry_unit"', tucked.group(1))
        self.assertIn("libra", squash(tucked.group(1)))

    def test_confirmar_cambio_sits_next_to_the_save_button_not_in_the_price_card(self):
        html = self.page()
        confirm = html.index('id="id_confirm"')
        save = html.index("Guardar cambios")

        self.assertLess(confirm, save)
        self.assertNotIn("</fieldset>", html[confirm:save])
        self.assertLess(save - confirm, 2500)

    def test_confirmar_cambio_is_still_a_named_checkbox_of_the_product_form(self):
        html = self.page()
        start = html.index('<form method="post" class="flex flex-col gap-5')
        end = html.index("</form>", start)

        self.assertRegex(html[start:end], r'<input type="checkbox" name="confirm" id="id_confirm"')


class DeliveryStageTests(SalesTestCase):
    """E9: delivery orders go through «En camino»; the card says which kind it is."""

    def test_five_columns_keep_the_scrolling_row_and_the_live_page_has_them(self):
        response = self.client.get(reverse("orders:board"))
        html = response.content.decode()

        self.assertEqual(
            re.findall(r'data-kanban-col="(\w+)"', html),
            ["confirmed", "preparing", "ready", "out_for_delivery", "delivered"],
        )


class DoorCodeAndRefundByDeliveryTypeTests(SalesTestCase):
    """E9 migration: the door code is redeemed at «Listo» for a pick-up and at «En camino» for a
    delivery; a refund is possible from «En camino» too (SQL and refund.py allow it)."""

    def modal(self, status, delivery_type):
        order = make_order(status, name="Lucía")
        order.delivery_type = delivery_type
        order = with_labels(order)
        html = board([order], status=status, late_after_hours=4)
        return re.search(r"<dialog.*?</dialog>", html, re.S).group(0)

    def test_a_pickup_order_that_is_ready_takes_the_code(self):
        self.assertIn("data-code-form", self.modal("ready", "pickup"))

    def test_a_delivery_order_that_is_ready_does_not_take_the_code_yet(self):
        dialog = self.modal("ready", "delivery")

        self.assertNotIn("data-code-form", dialog)
        self.assertIn("El código se valida cuando el pedido va En camino.", dialog)

    def test_a_delivery_order_on_its_way_takes_the_code(self):
        self.assertIn("data-code-form", self.modal("out_for_delivery", "delivery"))

    def test_a_pickup_order_that_is_not_ready_says_when_the_code_is_checked(self):
        dialog = self.modal("preparing", "pickup")

        self.assertNotIn("data-code-form", dialog)
        self.assertIn("El código se valida cuando el pedido está Listo para recoger.", dialog)

    def test_the_refund_form_is_there_while_the_order_is_on_its_way(self):
        self.assertIn("data-refund", self.modal("out_for_delivery", "delivery"))

    def test_the_refund_form_keeps_showing_in_the_other_stages(self):
        for status in ("confirmed", "preparing", "ready", "delivered"):
            with self.subTest(status=status):
                self.assertIn("data-refund", self.modal(status, "pickup"))
