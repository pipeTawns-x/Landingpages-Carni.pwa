"""UI tests of round 3 for the frame and the orders board of the panel (`panel-ui`).

Eduardo: "El menú lista exactamente: Inicio, Pedidos, Entregas, Inventario, Productos y precios,
Clientes, Compras, Descuentos, Lealtad, Asistente, Agenda, Productividad y Ajustes, sin BuildAds
ni ProductAds." and "El kanban sube al nivel de `verdara-dashboard`: tiempos, alerta de atraso y
un pedido de ejemplo «segundo lote»."

The exact menu and its order are pinned in test_ui_frame.py; here every entry has to open a real
page. The board gets the times of each stage, the late alert and an example second-lot card that is
visibly an example. The stylesheet is committed (Docker is not needed to read it), so the board may
only use classes it already defines.
"""

import datetime
import re
import uuid
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.db import models
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.urls import resolve, reverse
from django.utils import timezone

from panel.test_descuentos import DiscountsTestCase
from panel.test_stylesheet import classes_missing_from
from panel.test_ui_tablero import make_order
from ventas.models import PanelOrder
from ventas.tests.support import SalesTestCase
from ventas.views.comun import with_labels


def sidebar_links(html):
    nav = re.search(r'<aside.*?<nav aria-label="Secciones del panel".*?</nav>', html, flags=re.S)
    return re.findall(r'<a href="([^"]+)"[^>]*>.*?<span>([^<]+)</span>', nav.group(0), flags=re.S)


class EveryMenuEntryOpensARealPageTests(SalesTestCase):
    def test_the_sidebar_has_thirteen_links_and_none_goes_to_an_ad_product(self):
        links = sidebar_links(self.client.get(reverse("panel:inicio")).content.decode())

        self.assertEqual(len(links), 13)
        for href, _label in links:
            self.assertNotIn("ads", href.lower())

    def test_each_entry_answers_200_and_is_not_the_coming_soon_page(self):
        links = sidebar_links(self.client.get(reverse("panel:inicio")).content.decode())

        for href, label in links:
            with self.subTest(entry=label):
                response = self.client.get(href)
                self.assertEqual(response.status_code, 200)
                self.assertTemplateNotUsed(response, "panel/proximamente.html")
                self.assertNotIn("Página en desarrollo", response.content.decode())


class EntregasTemplateTests(SalesTestCase):
    """The menu entry "Entregas" opens panel/entregas.html with the paid, not delivered orders.

    The view's context (`domicilio`, `recoger`, `late_after_minutes`) is pinned in
    test_entregas.py; these tests pin what the template draws from it.
    """

    def test_the_entregas_entry_opens_the_real_page(self):
        response = self.client.get(reverse("panel:entregas"))

        self.assertTemplateUsed(response, "panel/entregas.html")
        self.assertTemplateNotUsed(response, "panel/proximamente.html")

    def render(self, **context):
        request = RequestFactory().get(reverse("panel:entregas"))
        request.resolver_match = resolve(reverse("panel:entregas"))
        request.user = None
        return render_to_string("panel/entregas.html", context, request=request)

    def order(self, status, delivery_type, address, late=False):
        order = with_labels(make_order(status, name="Lucía", total="385.00"))
        order.delivery_type = delivery_type
        order.delivery_address = address
        order.customer_phone = "4441234567"
        order.is_late = late
        return order

    def test_it_splits_what_leaves_the_store_by_how_it_leaves(self):
        # Fixtures: two orders written for this test, not data of the shop.
        home = self.order("ready", "delivery", {"address": "Av. Carranza 100"})
        pickup = self.order("preparing", "pickup", {})

        html = self.render(domicilio=[home], recoger=[pickup], late_after_minutes=240)

        self.assertRegex(html, r"A domicilio</span><span[^>]*>1</span>")
        self.assertRegex(html, r"Para recoger en tienda</span><span[^>]*>1</span>")
        self.assertIn("Av. Carranza 100", html)
        self.assertIn("más de 4 h sin entregarse", html)
        self.assertEqual(html.count("data-delivery-card"), 2)

    def test_a_late_order_is_marked_in_words_and_with_the_danger_border(self):
        late = self.order("ready", "delivery", {"street": "Calle 5"}, late=True)

        html = self.render(domicilio=[late], recoger=[], late_after_minutes=240)

        self.assertIn("data-late", html)
        self.assertIn("border-danger", html)
        self.assertIn(">Atrasado<", html)

    def test_a_paid_order_reads_pagado_like_the_board_not_confirmado(self):
        # Rule 1: an order is born paid, so its first status is called Pagado everywhere.
        paid = self.order("confirmed", "delivery", {"address": "Calle 5"})

        html = self.render(domicilio=[paid], recoger=[], late_after_minutes=240)

        self.assertIn(">Pagado</li>", html)
        self.assertNotIn("Confirmado", html)

    def test_it_says_when_there_is_nothing_to_send(self):
        html = self.render(domicilio=[], recoger=[], late_after_minutes=240)

        self.assertIn("Sin envíos pendientes.", html)
        self.assertIn("Sin pedidos para recoger.", html)
        self.assertNotIn("data-delivery-card", html)

    def test_an_address_may_be_missing(self):
        html = self.render(
            domicilio=[self.order("ready", "delivery", {})], recoger=[], late_after_minutes=240
        )

        self.assertIn("Sin dirección registrada", html)

    def test_the_page_only_uses_classes_the_committed_stylesheet_defines(self):
        css = Path(finders.find("panel/panel.css")).read_text(encoding="utf-8")
        html = (Path(settings.BASE_DIR) / "templates" / "panel" / "entregas.html").read_text(
            encoding="utf-8"
        )

        self.assertEqual(classes_missing_from(css, html), [])


def render_board(columns, **extra):
    request = RequestFactory().get(reverse("orders:board"))
    request.resolver_match = resolve(reverse("orders:board"))
    request.user = None
    return render_to_string("ventas/tablero.html", {"columns": columns, **extra}, request=request)


def aged_order(status, paid_ago, in_stage):
    """A paid order created `paid_ago` ago whose status changed `in_stage` ago (a fixture)."""
    now = timezone.now()
    row = PanelOrder(
        order_id=uuid.uuid4(),
        status=status,
        channel="web",
        customer_name="Lucía",
        delivery_type="pickup",
        delivery_address={},
        currency="MXN",
        total_mxn=Decimal("100.00"),
        created_at=now - paid_ago,
        updated_at=now - in_stage,
        lines=[],
    )
    # The mirror is read-only for Django: write it the way the database would.
    models.Model.save(row, force_insert=True)
    return row


class ExampleSecondLotTests(SalesTestCase):
    def html(self):
        return self.client.get(reverse("orders:board")).content.decode()

    def example(self, html=None):
        found = re.search(r"<details[^>]*data-example-lot.*?</details>", html or self.html(), re.S)
        return found.group(0) if found else ""

    def test_an_empty_board_still_shows_the_example_second_lot_order(self):
        example = self.example()

        self.assertIn("Segundo lote", example)
        self.assertRegex(example, r"(?i)ejemplo")
        self.assertIn("No es un pedido real", example)

    def test_the_example_is_inert_and_never_looks_like_a_live_card(self):
        example = self.example()

        self.assertTrue(example)
        for live in ("<form", "<button", "data-order-card", "data-advance", "commandfor"):
            with self.subTest(live=live):
                self.assertNotIn(live, example)

    def test_the_example_is_not_counted_in_the_columns(self):
        html = self.html()
        summary = re.search(r"<dl data-board-summary.*?</dl>", html, re.S).group(0)

        self.assertEqual(re.findall(r"tabular-nums\">(\d+)</dd>", summary), ["0", "0", "0", "0"])
        self.assertEqual(html.count("data-order-card"), 0)

    def test_the_example_says_what_a_second_lot_is(self):
        self.assertIn("se vendió sin stock", self.example())


class StageTimesTests(SalesTestCase):
    def test_a_card_in_preparation_says_how_long_it_has_been_there_and_since_it_was_paid(self):
        order = aged_order(
            "preparing",
            paid_ago=datetime.timedelta(hours=3),
            in_stage=datetime.timedelta(minutes=25),
        )
        columns = [
            {"status": "preparing", "label": "En preparación", "orders": [with_labels(order)]}
        ]

        html = render_board(columns)

        self.assertRegex(html, r"En preparación desde hace\s+25\s+minutos")
        self.assertRegex(html, r"Pagado hace\s+3\s+horas")

    def test_a_paid_card_does_not_repeat_the_stage_time(self):
        order = aged_order(
            "confirmed",
            paid_ago=datetime.timedelta(minutes=10),
            in_stage=datetime.timedelta(minutes=10),
        )
        columns = [{"status": "confirmed", "label": "Pagado", "orders": [with_labels(order)]}]

        # The example below the board carries its own times, so only the live cards are read.
        self.assertNotIn("desde hace", render_board(columns).split("<details")[0])

    def test_a_ready_card_says_how_long_it_has_been_waiting_at_the_counter(self):
        order = aged_order(
            "ready", paid_ago=datetime.timedelta(hours=2), in_stage=datetime.timedelta(minutes=40)
        )
        columns = [{"status": "ready", "label": "Listo", "orders": [with_labels(order)]}]

        self.assertRegex(render_board(columns), r"Listo desde hace\s+40\s+minutos")

    def test_the_stage_time_reads_the_largest_unit_when_the_view_gives_it(self):
        # `order.stage_ago` is what `with_labels` computes with depth=1, like `paid_ago`.
        order = aged_order(
            "preparing",
            paid_ago=datetime.timedelta(days=1, hours=2),
            in_stage=datetime.timedelta(days=1, hours=1),
        )
        order = with_labels(order)
        order.stage_ago = "1 día"
        columns = [{"status": "preparing", "label": "En preparación", "orders": [order]}]

        html = render_board(columns).split("<details")[0]

        self.assertRegex(html, r"En preparación desde hace\s+1 día\s*</time>")
        self.assertNotRegex(html, r"día,\s*\d")

    def test_a_ready_card_reads_the_same_way(self):
        order = with_labels(
            aged_order(
                "ready",
                paid_ago=datetime.timedelta(days=2),
                in_stage=datetime.timedelta(days=2, hours=1),
            )
        )
        order.stage_ago = "2 días"
        columns = [{"status": "ready", "label": "Listo", "orders": [order]}]

        html = render_board(columns).split("<details")[0]

        self.assertRegex(html, r"Listo desde hace\s+2 días\s*</time>")

    def test_the_time_is_a_machine_readable_element(self):
        order = aged_order(
            "preparing",
            paid_ago=datetime.timedelta(hours=1),
            in_stage=datetime.timedelta(minutes=5),
        )
        columns = [
            {"status": "preparing", "label": "En preparación", "orders": [with_labels(order)]}
        ]

        self.assertRegex(render_board(columns), r'<time datetime="[^"]+"[^>]*>[^<]*desde hace')


class LateAlertTests(SalesTestCase):
    def late_board(self, **extra):
        order = with_labels(make_order("preparing", name="Beto"))
        order.is_late = True
        columns = [{"status": "preparing", "label": "En preparación", "orders": [order]}]
        return render_board(columns, late_after_minutes=240, **extra)

    def test_a_late_card_carries_the_danger_border_and_the_word_atrasado(self):
        html = self.late_board()
        card = re.search(r"<li data-order-card.*?</li>\s*</ul>", html, re.S).group(0)

        self.assertIn("border-danger", card.split("<dialog")[0])
        self.assertIn(">Atrasado</span>", card)
        self.assertIn("data-late", card)

    def test_a_card_on_time_has_no_danger_border(self):
        order = with_labels(make_order("preparing", name="Beto"))
        order.is_late = False
        html = render_board(
            [{"status": "preparing", "label": "En preparación", "orders": [order]}],
            late_after_minutes=240,
        )

        self.assertNotIn("border-danger", html.split("<dialog")[0])

    def test_the_board_says_when_an_order_counts_as_late(self):
        self.assertIn("más de 4 h sin entregarse", self.late_board())

    def test_a_banner_counts_the_late_orders_when_the_view_gives_the_count(self):
        html = self.late_board(late_count=2)

        banner = re.search(r'<p role="status" data-late-banner[^>]*>(.*?)</p>', html, re.S)
        self.assertIsNotNone(banner)
        self.assertIn("2 pedidos atrasados", re.sub(r"\s+", " ", banner.group(1)))

    def test_the_banner_is_singular_for_one_and_absent_for_none(self):
        self.assertIn("1 pedido atrasado", re.sub(r"\s+", " ", self.late_board(late_count=1)))
        self.assertNotIn("data-late-banner", self.late_board(late_count=0))
        self.assertNotIn("data-late-banner", self.late_board())


class BoardStylesheetTests(SalesTestCase):
    def test_the_board_only_uses_classes_the_committed_stylesheet_defines(self):
        css = Path(finders.find("panel/panel.css")).read_text(encoding="utf-8")
        html = (
            Path(settings.BASE_DIR) / "ventas" / "templates" / "ventas" / "tablero.html"
        ).read_text(encoding="utf-8")

        self.assertEqual(classes_missing_from(css, html), [])

    def test_the_board_adds_no_script_and_no_inline_style(self):
        html = self.client.get(reverse("orders:board")).content.decode()

        for forbidden in ("<script", "<style", " style=", " onclick="):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, html)


class ProductFormPriceAndPhotoTests(DiscountsTestCase):
    """Eduardo: "Desde el panel, sin código, se cambia la foto y se fija el precio por pieza y
    por kilo." The form already fixes the price per kilo, per piece or per package and takes the
    photo; round 3 shows the price per piece of a kilo product that sells by piece (`piece_price`,
    which `backend` puts in the context) and says what to do without JavaScript.
    """

    def form_html(self, **extra):
        product = self.store["bistec"]
        response = self.client.get(reverse("inventory:update", args=[product.pk]))
        self.assertEqual(response.status_code, 200)
        context = {
            key: response.context[key]
            for key in ("product_form", "spec_form", "is_update", "product", "photo_upload")
        }
        context.update(extra)
        return render_to_string(
            "inventory/product_form.html", context, request=response.wsgi_request
        )

    def test_a_kilo_product_that_sells_by_piece_shows_its_price_per_piece(self):
        # Fixture values: what `backend` computes with `inventory.pricing.piece_price`.
        html = self.form_html(piece_price=Decimal("219.60"), piece_weight_kg=Decimal("0.400"))

        self.assertRegex(
            html,
            r"<span data-piece-price>Cada pieza: \$219\.60 \(0\.400 kg × precio por kg\)</span>",
        )
        self.assertIn("por kg", html)

    def test_without_a_piece_price_the_form_shows_only_the_kilo_prices(self):
        html = self.form_html()

        self.assertNotIn("data-piece-price", html)
        self.assertIn("por libra", html)

    def test_the_price_per_piece_is_not_a_field_to_type(self):
        html = self.form_html(piece_price=Decimal("264.86"))

        self.assertNotIn('name="piece_price"', html)

    def test_the_photo_has_a_way_to_set_it_without_javascript(self):
        html = self.form_html()

        self.assertIn('name="image_url"', html)
        self.assertIn("Imagen (ruta)", html)

    def test_the_form_only_uses_classes_the_committed_stylesheet_defines(self):
        css = Path(finders.find("panel/panel.css")).read_text(encoding="utf-8")
        for name in ("product_form.html", "product_list.html"):
            with self.subTest(template=name):
                html = (Path(settings.BASE_DIR) / "templates" / "inventory" / name).read_text(
                    encoding="utf-8"
                )
                self.assertEqual(classes_missing_from(css, html), [])
