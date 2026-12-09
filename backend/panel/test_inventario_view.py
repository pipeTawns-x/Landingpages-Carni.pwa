"""The Inventario page of the panel renders the real stock, its ledger and the history (rule 4)."""

from decimal import Decimal

from django.db import models
from django.test import TestCase
from django.urls import reverse

from inventory.models import Category, Product
from panel.tests import sign_in_as_panel_admin
from ventas.models import StockMovement


def movement(product, delta, reason, **fields):
    row = StockMovement(product=product, delta=Decimal(delta), reason=reason, **fields)
    models.Model.save(row, force_insert=True)
    return row


class InventarioViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        meat = Category.objects.create(name="Res", slug="res")
        cls.arrachera = Product.objects.create(
            category=meat, name="Arrachera", price_per_kg=Decimal("400.00"), stock=Decimal("3.000")
        )
        cls.pollo = Product.objects.create(
            category=meat,
            name="Pollo entero",
            price_per_kg=Decimal("90.00"),
            price_unit="piece",
            sale_modes=["pieces"],
            stock=Decimal("4"),
        )

    def setUp(self):
        sign_in_as_panel_admin(self.client)

    def get(self):
        return self.client.get(reverse("panel:inventario"))

    def test_it_renders_the_inventario_page_not_the_in_development_one(self):
        response = self.get()

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "panel/inventario.html")
        self.assertTemplateNotUsed(response, "panel/proximamente.html")

    def test_each_product_comes_with_its_unit_stock_and_availability(self):
        products = {p["name"]: p for p in self.get().context["products"]}

        self.assertEqual(products["Arrachera"]["unit"], "kg")
        self.assertEqual(products["Arrachera"]["stock"], Decimal("3.000"))
        self.assertEqual(products["Pollo entero"]["unit"], "piece")
        self.assertEqual(products["Pollo entero"]["stock"], 4)
        self.assertIsInstance(products["Pollo entero"]["stock"], int)
        self.assertEqual(products["Arrachera"]["availability"], "available")
        self.assertIsNone(products["Arrachera"]["available_from"])

    def test_the_history_is_the_ledger_newest_first(self):
        movement(self.arrachera, "3.000", "purchase", note="Llegó el camión")
        movement(self.pollo, "4", "purchase")

        rows = self.get().context["movements"]

        self.assertEqual([m["product_name"] for m in rows], ["Pollo entero", "Arrachera"])
        self.assertEqual(rows[1]["reason"], "purchase")
        self.assertEqual(rows[1]["note"], "Llegó el camión")
        self.assertEqual(rows[1]["delta"], Decimal("3.000"))

    def test_when_stock_equals_the_ledger_it_says_ok(self):
        movement(self.arrachera, "3.000", "purchase")
        movement(self.pollo, "4", "purchase")

        context = self.get().context

        self.assertTrue(context["ledger_ok"])
        self.assertEqual(context["ledger_mismatches"], [])

    def test_when_stock_and_ledger_differ_the_panel_names_the_product(self):
        movement(self.arrachera, "2.000", "purchase")
        movement(self.pollo, "4", "purchase")

        context = self.get().context

        self.assertFalse(context["ledger_ok"])
        self.assertEqual(
            context["ledger_mismatches"],
            [{"name": "Arrachera", "stock": Decimal("3.000"), "ledger_sum": Decimal("2.000")}],
        )

    def test_a_customer_never_sees_it(self):
        self.client.logout()

        response = self.get()

        self.assertEqual(response.status_code, 302)

    def test_low_stock_follows_the_same_threshold_as_the_home(self):
        from panel.metrics import LOW_STOCK_THRESHOLD

        Product.objects.filter(pk=self.arrachera.pk).update(stock=LOW_STOCK_THRESHOLD)
        Product.objects.filter(pk=self.pollo.pk).update(stock=LOW_STOCK_THRESHOLD + 1)

        products = {p["name"]: p for p in self.get().context["products"]}

        self.assertTrue(products["Arrachera"]["is_low"])
        self.assertFalse(products["Pollo entero"]["is_low"])
