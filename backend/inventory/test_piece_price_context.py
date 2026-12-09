"""The product form shows what one piece costs when a kilo product is also sold by the piece.

The price of a piece of a kilo product is not stored: it is the weight of a piece times the price
per kilo (`inventory.pricing.piece_price`), so the form context only carries the two numbers the
page needs, `piece_weight_kg` and `piece_price`, and both are None whenever the idea does not
apply (no pieces, a product priced per piece or per package, a product not saved yet).
"""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from inventory.models import Category, Product
from panel.tests import sign_in_as_panel_admin


class PiecePriceContextTests(TestCase):
    fixtures = ["categories.json"]

    def setUp(self):
        self.category = Category.objects.first()
        sign_in_as_panel_admin(self.client)

    def create(self, **fields):
        data = {
            "name": "Rib Eye",
            "category": self.category.pk,
            "price_per_kg": "549.00",
            "min_quantity_kg": "0",
            "stock": "5",
            "is_active": "on",
            **fields,
        }
        self.client.post(reverse("inventory:create"), data)
        return Product.objects.get(name="Rib Eye")

    def edit_page(self, product):
        return self.client.get(reverse("inventory:update", args=[product.pk]))

    def test_a_kilo_product_sold_by_piece_gets_the_weight_and_price_of_a_piece(self):
        product = self.create(sells_by_piece="on", avg_piece_weight_kg="0.4")

        response = self.edit_page(product)

        self.assertEqual(response.context["piece_weight_kg"], Decimal("0.400"))
        self.assertEqual(response.context["piece_price"], Decimal("219.60"))

    def test_the_price_of_a_piece_is_rounded_to_the_cent(self):
        product = self.create(
            price_per_kg="779.00", sells_by_piece="on", avg_piece_weight_kg="0.340"
        )

        self.assertEqual(self.edit_page(product).context["piece_price"], Decimal("264.86"))

    def test_without_the_switch_there_is_no_price_of_a_piece(self):
        product = self.create(avg_piece_weight_kg="0.4")

        response = self.edit_page(product)

        self.assertIsNone(response.context["piece_price"])
        self.assertIsNone(response.context["piece_weight_kg"])

    def test_a_product_priced_per_piece_has_no_second_price(self):
        product = self.create(price_unit="piece", sells_by_piece="on", avg_piece_weight_kg="0.4")

        response = self.edit_page(product)

        self.assertIsNone(response.context["piece_price"])

    def test_a_new_product_has_no_price_of_a_piece_yet(self):
        response = self.client.get(reverse("inventory:create"))

        self.assertIsNone(response.context["piece_price"])
        self.assertIsNone(response.context["piece_weight_kg"])

    def test_a_refused_save_still_shows_the_piece_price_of_what_was_typed(self):
        product = self.create(sells_by_piece="on", avg_piece_weight_kg="0.4")
        data = {
            "name": "Rib Eye",
            "category": self.category.pk,
            "price_per_kg": "600.00",
            "min_quantity_kg": "0",
            "stock": "-1",
            "is_active": "on",
            "sells_by_piece": "on",
            "avg_piece_weight_kg": "0.4",
            "confirm": "1",
        }

        response = self.client.post(reverse("inventory:update", args=[product.pk]), data)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["piece_price"], Decimal("240.00"))
