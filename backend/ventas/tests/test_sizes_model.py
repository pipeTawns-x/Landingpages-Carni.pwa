"""The mirror of `product_sizes` keeps the constraints of the table (20261129000001)."""

from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase

from inventory.models import Category, Product
from ventas.models import ProductSize


class ProductSizeConstraintTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name="Res", slug="res")
        self.product = Product.objects.create(
            category=category,
            name="Pierna",
            price_per_kg=Decimal("300.00"),
            sale_modes=["weight", "pieces"],
        )

    def refused(self, **fields):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ProductSize.objects.create(product=self.product, grams=340, **fields)

    def test_a_label_is_one_to_forty_characters_after_trimming(self):
        for label in ("", "   ", "x" * 41):
            with self.subTest(label=label):
                self.refused(label=label)

    def test_a_label_of_forty_characters_and_no_label_are_fine(self):
        ProductSize.objects.create(product=self.product, grams=340, label="x" * 40)
        ProductSize.objects.create(product=self.product, grams=500)

    def test_a_fixed_price_is_above_zero_or_null(self):
        for price in (Decimal("0"), Decimal("-1.00")):
            with self.subTest(price=price):
                self.refused(fixed_price=price)
