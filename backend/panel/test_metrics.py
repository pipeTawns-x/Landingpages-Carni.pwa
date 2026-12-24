"""Tests for panel.metrics: the read-only numbers the Inicio of the panel draws.

The orders live in the `panel_orders` mirror and the products in `products` and `product_costs`;
the tests write them the way the database would and only read them back through `metrics`.
"""

import datetime
from decimal import Decimal

from django.test import TestCase

from inventory.models import Product, ProductCost
from panel import metrics
from ventas.tests.support import make_store

TODAY = datetime.date(2026, 11, 25)  # A Wednesday.


class PriceMarginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = make_store()["bistec"].category
        Product.objects.update(is_active=False)

    def product(self, name, price, cost=None, yield_pct="100", **fields):
        product = Product.objects.create(
            category=self.category,
            name=name,
            price_per_kg=Decimal(price),
            sale_modes=["money", "weight"],
            **fields,
        )
        if cost is not None:
            ProductCost.objects.create(
                product=product, cost_per_kg=Decimal(cost), yield_pct=Decimal(yield_pct)
            )
        return product

    def test_the_margin_is_price_minus_cost_per_sellable_kilo(self):
        # 200 $/kg bought at 80 % yield is 250 $ per kilo that can be sold.
        self.product("Arrachera", "400.00", cost="200.00", yield_pct="80")

        (row,) = metrics.price_margins()

        self.assertEqual(row["name"], "Arrachera")
        self.assertEqual(row["cost_per_kg"], Decimal("250.00"))
        self.assertEqual(row["margin_mxn"], Decimal("150.00"))
        self.assertEqual(row["margin_pct"], Decimal("37.5"))

    def test_the_thinnest_margin_comes_first_and_a_loss_is_negative(self):
        self.product("Bistec de res", "220.00", cost="150.00")
        self.product("Molida", "180.00", cost="200.00")

        rows = metrics.price_margins()

        self.assertEqual([row["name"] for row in rows], ["Molida", "Bistec de res"])
        self.assertEqual(rows[0]["margin_mxn"], Decimal("-20.00"))
        self.assertTrue(rows[0]["is_loss"])
        self.assertFalse(rows[1]["is_loss"])

    def test_a_product_without_cost_or_inactive_is_left_out(self):
        self.product("Sin costo", "100.00")
        self.product("Inactivo", "100.00", cost="50.00", is_active=False)

        self.assertEqual(metrics.price_margins(), [])

    def test_it_counts_the_products_without_a_cost(self):
        self.product("Sin costo", "100.00")
        self.product("Con costo", "100.00", cost="50.00")

        self.assertEqual(metrics.products_without_cost(), 1)


class LowStockTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = make_store()["bistec"].category
        Product.objects.update(is_active=False)

    def product(self, name, stock, **fields):
        return Product.objects.create(
            category=self.category,
            name=name,
            price_per_kg=Decimal("100.00"),
            stock=Decimal(stock),
            sale_modes=["money", "weight"],
            **fields,
        )

    def test_products_at_or_below_the_threshold_lowest_first(self):
        self.product("Chuleta", "5")
        self.product("Costilla", "1.5")
        self.product("Suficiente", "5.001")

        rows = metrics.low_stock()

        self.assertEqual([row["name"] for row in rows], ["Costilla", "Chuleta"])
        self.assertEqual(rows[0]["stock"], "1.5")
        self.assertEqual(rows[0]["unit"], "kg")

    def test_an_empty_product_is_flagged_as_out(self):
        self.product("Agotado", "0")

        (row,) = metrics.low_stock()

        self.assertTrue(row["is_out"])

    def test_inactive_products_are_not_listed(self):
        self.product("Inactivo", "0", is_active=False)

        self.assertEqual(metrics.low_stock(), [])
