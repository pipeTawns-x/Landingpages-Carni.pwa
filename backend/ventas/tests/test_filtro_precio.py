"""Tests of the price range and the order of the catalogue, on the page and through the API.

What is compared is the price of today, the one the card shows: a cut on offer is found by what
it costs now and not by its list price.
"""

import re
from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from inventory.models import Category, Product, Promotion
from ventas import catalog
from ventas.filtros import PriceFilter

CARD = re.compile(r'data-product-id="(\d+)"')


class PriceCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.red = Category.objects.create(name="Carnes Rojas", slug="carnes-rojas", order=1)
        cls.pork = Category.objects.create(name="Cerdo", slug="cerdo", order=2)
        cls.molida = cls.product(cls.red, "Molida", "140.00")
        cls.bistec = cls.product(cls.red, "Bistec", "200.00")
        cls.ribeye = cls.product(cls.red, "Ribeye", "1549.00")
        cls.chuleta = cls.product(cls.pork, "Chuleta", "99.90")

    @staticmethod
    def product(category, name, price, **fields):
        return Product.objects.create(
            category=category, name=name, price_per_kg=Decimal(price), **fields
        )

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.url = reverse("ventas:catalogo")

    def offer(self, product, kind, value):
        now = timezone.now()
        return Promotion.objects.create(
            product=product,
            kind=kind,
            value=Decimal(value),
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(hours=1),
        )

    def page(self, **params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        return re.sub(r"\s+", " ", response.content.decode())

    def shown(self, **params):
        names = dict(Product.objects.values_list("pk", "name"))
        return [names[int(pk)] for pk in CARD.findall(self.page(**params))]


class RangeTests(PriceCase):
    def test_only_what_costs_between_the_two_prices_is_listed_both_ends_included(self):
        self.assertEqual(self.shown(precio_desde="140", precio_hasta="200"), ["Bistec", "Molida"])

    def test_one_end_alone_is_enough(self):
        self.assertEqual(self.shown(precio_desde="200"), ["Bistec", "Ribeye"])
        self.assertEqual(self.shown(precio_hasta="140"), ["Chuleta", "Molida"])

    def test_the_cents_count(self):
        self.assertEqual(self.shown(precio_hasta="99.90"), ["Chuleta"])
        self.assertEqual(self.shown(precio_hasta="99.89"), [])

    def test_the_price_compared_is_the_one_of_today(self):
        self.offer(self.ribeye, "fixed_price", "150.00")
        self.offer(self.bistec, "percent", "50")

        self.assertEqual(self.shown(precio_desde="140", precio_hasta="200"), ["Molida", "Ribeye"])
        self.assertEqual(self.shown(precio_hasta="100"), ["Bistec", "Chuleta"])

    def test_the_two_prices_typed_the_other_way_round_mean_the_same(self):
        self.assertEqual(self.shown(precio_desde="200", precio_hasta="140"), ["Bistec", "Molida"])

    def test_the_commas_of_the_thousands_and_the_sign_are_read(self):
        self.assertEqual(self.shown(precio_desde="$1,500"), ["Ribeye"])

    def test_what_is_not_a_price_is_ignored(self):
        everything = ["Bistec", "Chuleta", "Molida", "Ribeye"]
        for typed in ("abc", "-5", "NaN", "Infinity", "1e999999", "9" * 40, "\x00", " "):
            with self.subTest(typed=typed):
                self.assertEqual(self.shown(precio_desde=typed), everything)

    def test_it_adds_to_the_category_and_to_the_search(self):
        self.assertEqual(self.shown(precio_hasta="150", category=self.red.pk), ["Molida"])
        self.assertEqual(self.shown(precio_hasta="150", q="chu"), ["Chuleta"])


class OrderTests(PriceCase):
    def test_without_an_order_the_names_go_from_a_to_z(self):
        for asked in ("", "otra", "nombre; drop"):
            with self.subTest(asked=asked):
                self.assertEqual(self.shown(orden=asked), ["Bistec", "Chuleta", "Molida", "Ribeye"])

    def test_the_cheapest_first(self):
        self.assertEqual(self.shown(orden="precio"), ["Chuleta", "Molida", "Bistec", "Ribeye"])

    def test_the_most_expensive_first(self):
        self.assertEqual(self.shown(orden="-precio"), ["Ribeye", "Bistec", "Molida", "Chuleta"])

    def test_the_newest_first(self):
        self.assertEqual(self.shown(orden="nuevo"), ["Chuleta", "Ribeye", "Bistec", "Molida"])

    def test_an_offer_moves_its_product(self):
        self.offer(self.ribeye, "amount_off", "1500.00")

        self.assertEqual(self.shown(orden="precio"), ["Ribeye", "Chuleta", "Molida", "Bistec"])

    def test_the_order_asked_for_wins_over_the_one_of_a_search(self):
        self.product(self.red, "Paquete", "90.00", description="Con ribeye")

        self.assertEqual(self.shown(q="ribeye"), ["Ribeye", "Paquete"])
        self.assertEqual(self.shown(q="ribeye", orden="precio"), ["Paquete", "Ribeye"])


class TrayTests(PriceCase):
    """Every order can be walked a tray at a time without repeating or losing a product."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        for number in range(30):
            cls.product(cls.red, f"Corte {number % 7}", f"{100 + number % 5}.50")

    def test_the_api_walks_every_order_and_the_page_shows_the_same(self):
        url = reverse("api:producto-list")
        for order in ("precio", "-precio", "nuevo", ""):
            with self.subTest(order=order):
                asked = {"orden": order, "precio_desde": "100", "precio_hasta": "200"}
                tray = self.client.get(url, asked).json()
                found = [one["id"] for one in tray["productos"]]
                self.assertEqual(
                    [int(pk) for pk in CARD.findall(self.page(**asked))], found, "the first tray"
                )
                while tray["siguiente"]:
                    tray = self.client.get(tray["siguiente"]).json()
                    found += [one["id"] for one in tray["productos"]]
                expected, _, _ = catalog.from_address(catalog.active_products(), asked)
                self.assertEqual(found, [product.pk for product in expected])
                self.assertEqual(len(set(found)), 32)

    def test_a_price_that_an_offer_changes_halfway_does_not_break_the_walk(self):
        url = reverse("api:producto-list")
        tray = self.client.get(url, {"orden": "precio"}).json()
        self.offer(self.ribeye, "fixed_price", "101.50")

        self.assertEqual(self.client.get(tray["siguiente"]).status_code, 200)


class FormTests(PriceCase):
    def test_the_form_keeps_what_was_asked_and_works_without_script(self):
        html = self.page(precio_desde="20", precio_hasta="$1,200.50", orden="-precio", q="b")
        form = html.split('class="tw-filtro"')[1].split("</form>")[0]

        self.assertRegex(form, r'<input[^>]*name="precio_desde"[^>]*value="20"')
        self.assertRegex(form, r'<input[^>]*name="precio_hasta"[^>]*value="1,200.50"')
        self.assertIn('<option value="-precio" selected>Más caro</option>', form)
        self.assertRegex(form, r'<input type="hidden" name="q" value="b">')
        self.assertRegex(form, r'<button type="submit"[^>]*>Aplicar</button>')
        for name in ("Precio desde", "Precio hasta", "Ordenar"):
            self.assertIn(name, form)

    def test_what_is_not_a_price_does_not_come_back_in_the_box(self):
        html = self.page(precio_desde='"><script>', precio_hasta="abc")

        self.assertNotIn("abc", html)
        self.assertNotIn('<script>"', html)
        self.assertRegex(html, r'<input[^>]*name="precio_desde"[^>]*value=""')

    def test_the_categories_and_the_next_tray_keep_the_filter(self):
        for number in range(20):
            self.product(self.red, f"Corte {number:02d}", "150.00")
        html = self.page(precio_desde="100", orden="precio")
        chips = html.split('class="tw-filter-carril"')[1].split("</nav>")[0]

        self.assertIn(
            f'href="/productos/?category={self.pork.pk}&amp;precio_desde=100&amp;orden=precio"',
            chips,
        )
        self.assertIn('href="/productos/?precio_desde=100&amp;orden=precio"', chips)
        following = re.search(r'data-more-from="([^"]+)"', html)[1]
        self.assertIn("precio_desde=100", following)
        self.assertIn("orden=precio", following)

    def test_the_range_in_use_is_written_and_can_be_taken_off(self):
        html = self.page(precio_desde="100", precio_hasta="200", category=self.red.pk)

        self.assertIn("De $100 a $200", html)
        self.assertRegex(
            html, rf'<a href="/productos/\?category={self.red.pk}"[^>]*>Quitar precio</a>'
        )
        self.assertNotIn("Quitar precio", self.page())

    def test_a_range_with_nothing_in_it_says_so(self):
        html = self.page(precio_desde="5000")

        self.assertIn("No hay cortes desde $5,000", html)
        self.assertNotIn("producto-card", html)


class PriceFilterTests(TestCase):
    def test_the_words_of_each_range(self):
        for asked, words in (
            ({"precio_desde": "20", "precio_hasta": "100"}, "de $20 a $100"),
            ({"precio_desde": "1500.5"}, "desde $1,500.50"),
            ({"precio_hasta": "100"}, "hasta $100"),
            ({}, ""),
        ):
            with self.subTest(asked=asked):
                self.assertEqual(PriceFilter.from_address(asked).words, words)
