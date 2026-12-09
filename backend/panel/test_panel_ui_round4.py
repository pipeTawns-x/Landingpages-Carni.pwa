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
from ventas.tests.support import SalesTestCase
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

    def test_no_card_border_is_red_sand_or_danger_whatever_the_order_is(self):
        for late in (False, True):
            with self.subTest(late=late):
                order = self.late_order(late, second_batch=True)

                tag = self.card_open_tag(board([order], late_after_minutes=240))

                for color in ("border-red", "border-danger", "border-sand"):
                    self.assertNotIn(color, tag)

    def test_only_a_late_card_changes_its_background(self):
        late = self.card_open_tag(board([self.late_order(True)], late_after_minutes=240))
        calm = self.card_open_tag(board([self.late_order(False)], late_after_minutes=240))

        self.assertIn("bg-surface-3", late)
        self.assertNotIn("bg-surface-3", calm)
        self.assertIn("bg-surface-2", calm)

    def test_a_late_card_keeps_its_atrasado_pill_and_a_calm_one_has_none(self):
        late = live(board([self.late_order(True)], late_after_minutes=240))
        calm = live(board([self.late_order(False)], late_after_minutes=240))

        self.assertIn(">Atrasado</span>", late)
        self.assertNotIn("Atrasado", calm)

    def test_the_second_lot_card_is_told_by_its_pill_not_by_its_border(self):
        html = live(board([self.late_order(False, second_batch=True)], late_after_minutes=240))

        self.assertIn(">Segundo lote</span>", html)


class BoardSummaryTests(SalesTestCase):
    def summary(self, **extra):
        html = live(board(late_after_minutes=240, **extra))
        found = re.search(r"<dl[^>]*data-board-summary.*?</dl>", html, re.S)
        return squash(found.group(0)) if found else ""

    def test_the_tiles_that_repeated_the_column_counts_are_gone(self):
        text = self.summary(open_count=5, late_count=2, today_count=9, avg_stage_label="35 minutos")

        for column in ("Pagado", "En preparación", "Listo", "Entregado"):
            self.assertNotIn(column, text)

    def test_the_summary_shows_what_the_server_gives(self):
        text = self.summary(open_count=5, late_count=2, today_count=9, avg_stage_label="35 minutos")

        self.assertIn("Abiertos 5", text)
        self.assertIn("Atrasados 2", text)
        self.assertIn("Pedidos hoy 9", text)
        self.assertIn("Tiempo medio en etapa 35 minutos", text)

    def test_a_tile_whose_value_the_server_does_not_give_is_not_drawn(self):
        text = self.summary(late_count=0)

        self.assertEqual(text, "Atrasados 0")

    def test_a_missing_average_is_not_drawn_as_a_number(self):
        self.assertNotIn("Tiempo medio", self.summary(open_count=0, avg_stage_label=None))

    def test_the_lateness_rule_is_a_compact_help_text_not_a_full_row(self):
        html = live(board(late_after_minutes=240))

        found = re.search(r"<details[^>]*data-late-rule[^>]*>(.*?)</details>", html, re.S)
        self.assertIsNotNone(found)
        self.assertIn("<summary", found.group(1))
        self.assertIn("más de 4 h sin entregarse", squash(found.group(1)))
        self.assertNotIn('<p class="mb-4 text-meta text-text-muted">Se marca', html)

    def test_the_late_banner_row_is_gone(self):
        self.assertNotIn("data-late-banner", live(board(late_count=3, late_after_minutes=240)))


class BoardActionsTests(SalesTestCase):
    def card(self, status="confirmed"):
        order = with_labels(make_order(status, name="Lucía"))
        column_label = {"confirmed": "Pagado", "preparing": "En preparación", "ready": "Listo"}
        html = board([order], status=status, late_after_minutes=240)
        return html, column_label[status]

    def test_the_forward_action_is_a_solid_button(self):
        for status in ("confirmed", "preparing", "ready"):
            with self.subTest(status=status):
                html, _ = self.card(status)
                form = re.search(r"<form data-advance.*?</form>", html, re.S).group(0)
                button = re.search(r'<button class="([^"]+)" type="submit"', form).group(1)

                self.assertIn("bg-red", button)
                self.assertIn("text-white", button)

    def test_ver_ticket_is_a_text_link_not_a_pill(self):
        html, _ = self.card()
        button = re.search(
            r'<button type="button" class="([^"]+)" commandfor[^>]*>Ver ticket', html
        )

        self.assertIsNotNone(button)
        self.assertIn("underline", button.group(1))
        self.assertNotIn("rounded-pill", button.group(1))
        self.assertNotIn("border ", button.group(1) + " ")

    def test_ver_ticket_keeps_opening_the_modal_without_script(self):
        html, _ = self.card()

        self.assertRegex(html, r'commandfor="pedido-[^"]+" command="show-modal"')
        self.assertNotIn("<script", html)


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


class EntregasLayoutTests(SalesTestCase):
    def page(self, domicilio=(), recoger=(), **extra):
        return render(
            "panel/entregas.html",
            "panel:entregas",
            {
                "domicilio": list(domicilio),
                "recoger": list(recoger),
                "late_after_minutes": 240,
                **extra,
            },
        )

    def order(self, delivery_type, late=False):
        order = with_labels(make_order("ready", name="Lucía"))
        order.delivery_type = delivery_type
        order.delivery_address = {"address": "Calle 5"} if delivery_type == "delivery" else {}
        order.is_late = late
        return order

    def test_the_page_has_a_cards_column_and_a_summary_rail(self):
        html = self.page([self.order("delivery")], [self.order("pickup")])

        grid = re.search(r'<div[^>]*data-deliveries-layout[^>]*class="([^"]+)"', html) or re.search(
            r'<div class="([^"]+)"[^>]*data-deliveries-layout', html
        )
        self.assertIsNotNone(grid)
        self.assertIn("lg:grid-cols-3", grid.group(1))
        self.assertRegex(html, r"<div[^>]*data-deliveries-main[^>]*lg:col-span-2")
        self.assertRegex(html, r"<aside[^>]*data-deliveries-rail")

    def test_both_types_are_in_the_cards_column(self):
        html = self.page([self.order("delivery")], [self.order("pickup")])
        main = re.search(r"<div[^>]*data-deliveries-main.*?</aside>", html, re.S).group(0)

        self.assertEqual(main.count('data-deliveries="'), 2)

    def test_the_rail_counts_each_type_and_the_late_ones(self):
        html = self.page(
            [self.order("delivery", late=True), self.order("delivery")],
            [self.order("pickup")],
            late_count=1,
        )
        rail = squash(re.search(r"<aside[^>]*data-deliveries-rail.*?</aside>", html, re.S).group(0))

        self.assertIn("A domicilio 2", rail)
        self.assertIn("Para recoger 1", rail)
        self.assertIn("Atrasados 1", rail)

    def test_the_rail_skips_the_late_count_when_the_server_does_not_give_it(self):
        html = self.page([self.order("delivery")], [])
        rail = squash(re.search(r"<aside[^>]*data-deliveries-rail.*?</aside>", html, re.S).group(0))

        self.assertNotIn("Atrasados", rail)
        self.assertIn("A domicilio 1", rail)

    def test_an_empty_day_still_draws_the_rail_with_zeros(self):
        rail = squash(
            re.search(r"<aside[^>]*data-deliveries-rail.*?</aside>", self.page(), re.S).group(0)
        )

        self.assertIn("A domicilio 0", rail)
        self.assertIn("Para recoger 0", rail)


class DeliveryStageTests(SalesTestCase):
    """E9: delivery orders go through «En camino»; the card says which kind it is."""

    def order(self, status, delivery_type="delivery"):
        order = with_labels(make_order(status, name="Lucía"))
        order.delivery_type = delivery_type
        order.is_delivery = delivery_type == "delivery"
        order.delivery_label = "Envío a domicilio" if order.is_delivery else "Recoger en tienda"
        if status == "ready":
            order.status_label = "Listo para envío" if order.is_delivery else "Listo para recoger"
        if status == "out_for_delivery":
            order.status_label = "En camino"
        order.moves = [("delivered", "Entregado")] if status == "out_for_delivery" else order.moves
        return order

    def page(self, orders, status):
        labels = {"ready": "Listo", "out_for_delivery": "En camino"}
        return (
            board(orders, status=status, late_after_minutes=240)
            if status not in labels
            else (
                render(
                    "ventas/tablero.html",
                    "orders:board",
                    {
                        "columns": [{"status": status, "label": labels[status], "orders": orders}],
                        "late_after_minutes": 240,
                    },
                )
            )
        )

    def test_the_en_camino_column_is_drawn_with_its_orders(self):
        html = self.page([self.order("out_for_delivery")], "out_for_delivery")

        self.assertIn('data-kanban-col="out_for_delivery"', html)
        self.assertRegex(html, r'id="col-out_for_delivery"[^>]*>\s*<span>En camino</span>')
        self.assertIn('data-order-status="out_for_delivery"', html)

    def test_the_type_chip_is_the_one_the_server_gives(self):
        for delivery_type, label in (
            ("delivery", "Envío a domicilio"),
            ("pickup", "Recoger en tienda"),
        ):
            with self.subTest(delivery_type=delivery_type):
                html = self.page([self.order("ready", delivery_type)], "ready")

                self.assertIn(f">{label}</li>", html)

    def test_the_stage_line_uses_the_status_label_of_the_order(self):
        ready = self.page([self.order("ready", "delivery")], "ready")
        out = self.page([self.order("out_for_delivery")], "out_for_delivery")

        self.assertRegex(ready, r"Listo para envío desde hace")
        self.assertRegex(out, r"En camino desde hace")

    def test_the_move_buttons_come_from_the_order_and_there_is_no_cancel(self):
        html = self.page([self.order("out_for_delivery")], "out_for_delivery")
        forms = re.findall(r"<form data-advance.*?</form>", html, re.S)

        self.assertEqual(len(forms), 1)
        self.assertIn('name="status" value="delivered"', forms[0])
        self.assertIn(">Entregado</button>", forms[0])
        self.assertNotIn("cancelled", html)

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
        html = board([order], status=status, late_after_minutes=240)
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
