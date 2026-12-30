"""Searching without accents: «carbon» finds «Carbón de Mezquite» in every search of the store."""

from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from inventory.models import Category, Product
from panel.inventario import find_products
from ventas import catalog


class SearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        shelf = Category.objects.create(name="Complementos", slug="complementos")
        for name, description in (
            ("Carbón de Mezquite", "Bolsa de 3 kg"),
            ("Encendedor", "Para prender el carbón"),
            ("Piña Asada", ""),
            ("Jamon 50% Pavo", None),
        ):
            Product.objects.create(
                category=shelf, name=name, description=description, price_per_kg=Decimal("90")
            )

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def found(self, query):
        products, _ = catalog.filtered(catalog.active_products(), query, "")
        return [product.name for product in products]

    def test_accents_capitals_and_spare_spaces_do_not_matter(self):
        for typed in ("carbon", "carbón", "CARBON", "CARBÓN", " Carbon ", "carbo\u0301n"):
            with self.subTest(typed=typed):
                self.assertEqual(self.found(typed), ["Carbón de Mezquite", "Encendedor"])

    def test_an_accent_that_is_not_in_the_name_does_not_get_in_the_way(self):
        self.assertEqual(self.found("jamón"), ["Jamon 50% Pavo"])
        self.assertEqual(self.found("pina"), ["Piña Asada"])

    def test_the_signs_of_a_pattern_are_plain_text(self):
        self.assertEqual(self.found("50%"), ["Jamon 50% Pavo"])
        self.assertEqual(self.found("5_%"), [])
        self.assertEqual(self.found("%"), ["Jamon 50% Pavo"])

    def test_the_header_the_catalogue_the_api_and_the_inventory_search_the_same_way(self):
        live = self.client.get(reverse("ventas:buscar"), {"q": "carbon"}).json()["resultados"]
        self.assertEqual([one["nombre"] for one in live], ["Carbón de Mezquite", "Encendedor"])

        page = self.client.get(reverse("ventas:catalogo"), {"q": "carbon"})
        self.assertContains(page, "Carbón de Mezquite")

        tray = self.client.get(reverse("api:producto-list"), {"q": "carbon"}).json()
        self.assertEqual(tray["total"], 2)

        stock = find_products({"q": "carbon", "category": "", "estado": ""})
        self.assertEqual({one.name for one in stock}, {"Carbón de Mezquite", "Encendedor"})
