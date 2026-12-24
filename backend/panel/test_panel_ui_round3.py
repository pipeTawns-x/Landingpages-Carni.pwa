"""UI tests of the orders board and of the product form of the panel.

Eduardo: "El kanban sube al nivel de `verdara-dashboard`: tiempos, alerta de atraso y un pedido de
ejemplo «segundo lote»." The board gets the times of each stage, the late alert and an example
second-lot card that is visibly an example. The stylesheet is committed (Docker is not needed to
read it), so the board may only use classes it already defines. The menu is pinned in
test_marco.py.
"""

import re
from decimal import Decimal

from django.template.loader import render_to_string
from django.test import RequestFactory
from django.urls import resolve, reverse

from panel.test_descuentos import DiscountsTestCase
from panel.test_ui_tablero import make_order
from ventas.tests.support import SalesTestCase
from ventas.views.comun import with_labels


def sidebar_links(html):
    nav = re.search(r'<aside.*?<nav aria-label="Secciones del panel".*?</nav>', html, flags=re.S)
    return re.findall(r'<a href="([^"]+)"[^>]*>.*?<span>([^<]+)</span>', nav.group(0), flags=re.S)


class EveryMenuEntryOpensARealPageTests(SalesTestCase):
    def test_each_entry_answers_200_and_only_the_ad_products_are_under_development(self):
        links = sidebar_links(self.client.get(reverse("panel:inicio")).content.decode())

        in_development = []
        for href, label in links:
            with self.subTest(entry=label):
                response = self.client.get(href)
                self.assertEqual(response.status_code, 200)
                if "Página en desarrollo" in response.content.decode():
                    in_development.append(label)
        self.assertEqual(in_development, ["BuildAds", "ProductAds"])


def render_board(columns, **extra):
    request = RequestFactory().get(reverse("orders:board"))
    request.resolver_match = resolve(reverse("orders:board"))
    request.user = None
    return render_to_string("ventas/tablero.html", {"columns": columns, **extra}, request=request)


class LateAlertTests(SalesTestCase):
    def late_board(self, **extra):
        order = with_labels(make_order("preparing", name="Beto"))
        order.is_late = True
        columns = [{"status": "preparing", "label": "En preparación", "orders": [order]}]
        return render_board(columns, late_after_hours=4, **extra)

    def test_the_board_says_when_an_order_counts_as_late(self):
        self.assertIn("pasa de 4 h sin entregarse", self.late_board())

    def test_the_late_tile_is_absent_when_the_view_gives_no_count(self):
        self.assertNotIn("data-late-count", self.late_board())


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

        start = html.index('<details class="foto-campo__ruta">')
        fold = html[start : html.index("</details>", start)]
        self.assertIn('name="image_url"', fold)
        self.assertIn("Dirección de la imagen", fold)

    def test_the_photo_waits_hidden_and_its_button_says_what_it_does(self):
        html = self.form_html(
            photo_upload={
                "supabase_url": "https://x.supabase.co",
                "supabase_key": "pk",
                "bucket": "b",
                "accept": "image/png",
                "max_bytes": 1,
                "product_id": 1,
            }
        )

        self.assertRegex(
            html, r'<label for="foto-archivo" class="boton-vidrio">.*?Subir foto<input'
        )
        self.assertRegex(html, r'<input type="file" id="foto-archivo" class="sr-only"')
        # With no photo yet the frame waits for the first one: foto.js shows it there.
        self.assertRegex(html, r"<img hidden [^>]*data-foto-vista")

    def test_an_address_that_is_refused_is_in_sight(self):
        product = self.store["bistec"]
        response = self.client.post(
            reverse("inventory:update", args=[product.pk]), {"image_url": "javascript:alert(1)"}
        )

        self.assertContains(response, '<details class="foto-campo__ruta" open>')
