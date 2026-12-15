"""cart.Cart and cart.CartItem: the counter's open ticket (on the real store).

A `Cart` is the ticket a cashier has open at the counter. Its products go through `CartItem`,
which keeps what a plain many-to-many cannot: how much of each product, and in which
of the counter's sale modes it was asked for.
"""

from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase

from cart.models import Cart, CartItem
from inventory import services
from inventory.models import Category
from product.models import Product
from ventas import domain


class CartTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        category = Category.objects.create(name="Res", slug="res")
        cls.cashier = get_user_model().objects.create_user("cajero")
        cls.arrachera = Product.objects.create(
            category=category, name="Arrachera", price_per_kg=Decimal("289.00")
        )
        cls.chorizo = Product.objects.create(
            category=category, name="Chorizo", price_per_kg=Decimal("120.00")
        )
        cls.cart = Cart.objects.create(user=cls.cashier)


class CartTests(CartTestCase):
    def test_the_ticket_belongs_to_a_user_of_the_project_user_model(self):
        user_field = Cart._meta.get_field("user")

        self.assertEqual(user_field.remote_field.model._meta.label, settings.AUTH_USER_MODEL)
        self.assertEqual(self.cart.user, self.cashier)

    def test_its_products_go_through_cart_item_and_keep_the_quantity_with_three_places(self):
        self.assertIs(Cart._meta.get_field("products").remote_field.through, CartItem)

        self.cart.products.add(
            self.arrachera,
            through_defaults={"quantity": Decimal("0.500"), "sale_mode": CartItem.SaleMode.WEIGHT},
        )

        line = CartItem.objects.get(cart=self.cart, product=self.arrachera)
        self.assertIsInstance(line.quantity, Decimal)
        self.assertEqual(line.quantity, Decimal("0.500"))
        self.assertEqual(str(line.quantity), "0.500")
        quantity = CartItem._meta.get_field("quantity")
        self.assertEqual((quantity.max_digits, quantity.decimal_places), (10, 3))
        self.assertEqual(list(self.cart.products.all()), [self.arrachera])

    def test_a_product_is_once_in_a_ticket_but_may_be_in_many_tickets(self):
        CartItem.objects.create(cart=self.cart, product=self.arrachera, quantity=Decimal("1.000"))
        other = Cart.objects.create(user=self.cashier)

        CartItem.objects.create(cart=other, product=self.arrachera, quantity=Decimal("2.000"))
        with self.assertRaises(IntegrityError), transaction.atomic():
            CartItem.objects.create(
                cart=self.cart, product=self.arrachera, quantity=Decimal("0.250")
            )

        self.assertEqual(CartItem.objects.filter(product=self.arrachera).count(), 2)

    def test_the_sale_modes_are_the_ones_the_counter_already_uses(self):
        self.assertEqual(set(CartItem.SaleMode.values), set(domain.MODE_LABELS))

        with self.assertRaises(IntegrityError), transaction.atomic():
            CartItem.objects.create(
                cart=self.cart,
                product=self.arrachera,
                quantity=Decimal("1.000"),
                sale_mode="by_the_slice",
            )
        with self.assertRaises(ValidationError) as refused:
            CartItem(
                cart=self.cart,
                product=self.arrachera,
                quantity=Decimal("1.000"),
                sale_mode="by_the_slice",
            ).clean_fields()
        self.assertEqual(list(refused.exception.message_dict), ["sale_mode"])

    def test_a_quantity_of_zero_or_less_is_refused_by_the_database(self):
        for quantity in (Decimal("0.000"), Decimal("-1.000")):
            with (
                self.subTest(quantity=quantity),
                self.assertRaises(IntegrityError),
                transaction.atomic(),
            ):
                CartItem.objects.create(cart=self.cart, product=self.arrachera, quantity=quantity)

        self.assertFalse(CartItem.objects.exists())

    def test_the_line_points_at_the_product_without_a_database_foreign_key(self):
        # `products` belongs to Supabase: Django must never ask the database for a constraint on it.
        self.assertIs(CartItem._meta.get_field("product").db_constraint, False)
        self.assertIs(CartItem._meta.get_field("cart").db_constraint, True)

    def test_deleting_the_ticket_deletes_its_lines_and_keeps_the_products(self):
        CartItem.objects.create(cart=self.cart, product=self.arrachera, quantity=Decimal("1.000"))
        CartItem.objects.create(cart=self.cart, product=self.chorizo, quantity=Decimal("0.500"))

        self.cart.delete()

        self.assertFalse(CartItem.objects.exists())
        self.assertEqual(Product.objects.count(), 2)

    def test_deleting_a_product_does_not_touch_the_tickets_that_sold_it(self):
        # A ticket is the evidence of a sale: what it sold stays, also when the product is gone.
        item = CartItem.objects.create(
            cart=self.cart, product=self.arrachera, quantity=Decimal("1.000")
        )
        pk = self.arrachera.pk

        outcome = services.delete_or_deactivate(self.arrachera)

        self.assertFalse(outcome.deactivated)
        self.assertFalse(Product.objects.filter(pk=pk).exists())
        item.refresh_from_db()
        self.assertEqual((item.product_id, item.quantity), (pk, Decimal("1.000")))

    def test_a_cashier_with_tickets_cannot_be_deleted(self):
        # A ticket is the evidence of a sale: its cashier is deactivated, never deleted from it.
        with self.assertRaises(ProtectedError):
            self.cashier.delete()

        self.assertTrue(Cart.objects.filter(pk=self.cart.pk).exists())
