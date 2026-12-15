"""product.Product: the product of the tickets, a proxy of the catalogue the store sells."""

from decimal import Decimal

from django.db import connection
from django.test import TestCase

from inventory.models import Category
from inventory.models import Product as CatalogueProduct
from product.models import Product


class ProductProxyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        category = Category.objects.create(name="Res", slug="res")
        cls.arrachera = CatalogueProduct.objects.create(
            category=category,
            name="Arrachera",
            description="Corte delgado de res",
            price_per_kg=Decimal("289.00"),
        )

    def test_it_is_a_proxy_of_the_real_catalogue_and_has_no_table_of_its_own(self):
        self.assertTrue(Product._meta.proxy)
        self.assertIs(Product._meta.concrete_model, CatalogueProduct)
        self.assertEqual(Product._meta.db_table, CatalogueProduct._meta.db_table)
        self.assertNotIn("product_product", connection.introspection.table_names())

    def test_it_returns_the_rows_of_the_real_catalogue(self):
        rows = list(Product.objects.all())

        self.assertEqual([row.pk for row in rows], [self.arrachera.pk])
        self.assertIsInstance(rows[0], Product)
        self.assertIsInstance(rows[0], CatalogueProduct)

    def test_its_name_description_and_price_are_the_ones_the_store_sells_with(self):
        row = Product.objects.get(pk=self.arrachera.pk)

        self.assertEqual(row.name, "Arrachera")
        self.assertEqual(row.description, "Corte delgado de res")
        self.assertEqual(row.price, Decimal("289.00"))
        self.assertIsInstance(row.price, Decimal)

    def test_its_price_is_read_only_the_catalogue_has_the_last_word(self):
        row = Product.objects.get(pk=self.arrachera.pk)

        with self.assertRaises(AttributeError):
            row.price = Decimal("1.00")
