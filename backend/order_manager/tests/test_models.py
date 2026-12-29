"""order_manager.Order: a paid ticket, and its link to the real order that Supabase owns."""

import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone

from cart.models import Cart
from order_manager.models import Order


class OrderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cashier = get_user_model().objects.create_user("cajero")
        cls.cart = Cart.objects.create(user=cls.cashier)

    def test_a_second_order_for_the_same_cart_raises_integrity_error(self):
        first = Order.objects.create(cart=self.cart, total=Decimal("150.00"))

        with self.assertRaises(IntegrityError), transaction.atomic():
            Order.objects.create(cart=self.cart, total=Decimal("20.00"))

        self.assertEqual(list(Order.objects.all()), [first])
        # Read the cart again: the refused instance was cached on the one in memory.
        self.assertEqual(Cart.objects.get(pk=self.cart.pk).order, first)

    def test_a_cart_without_an_order_is_still_a_ticket_and_other_carts_get_their_own(self):
        other = Cart.objects.create(user=self.cashier)

        Order.objects.create(cart=self.cart, total=Decimal("10.00"))
        Order.objects.create(cart=other, total=Decimal("20.00"))

        self.assertEqual(Order.objects.count(), 2)

    def test_a_ticket_that_was_charged_cannot_be_deleted(self):
        order = Order.objects.create(cart=self.cart, total=Decimal("100.00"))

        with self.assertRaises(ProtectedError):
            self.cart.delete()

        self.assertTrue(Order.objects.filter(pk=order.pk, cart=self.cart).exists())

    def test_the_total_is_a_decimal_with_two_places_and_never_negative(self):
        total = Order._meta.get_field("total")
        self.assertEqual((total.max_digits, total.decimal_places), (10, 2))

        order = Order.objects.create(cart=self.cart, total=Decimal("1234.50"))
        order = Order.objects.get(pk=order.pk)
        self.assertIsInstance(order.total, Decimal)
        self.assertEqual(str(order.total), "1234.50")

        other = Cart.objects.create(user=self.cashier)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Order.objects.create(cart=other, total=Decimal("-0.01"))

    def test_created_at_is_filled_by_the_server_when_the_order_is_born(self):
        before = timezone.now()

        order = Order.objects.create(cart=self.cart, total=Decimal("150.00"))

        self.assertTrue(timezone.is_aware(order.created_at))
        self.assertGreaterEqual(order.created_at, before)
        self.assertLessEqual(order.created_at, timezone.now())

    def test_it_links_to_the_real_order_by_a_unique_id_that_may_be_missing(self):
        link = Order._meta.get_field("supabase_order_id")
        # Only the link: the real order is a Supabase table, so there is no foreign key to it.
        self.assertFalse(link.is_relation)
        self.assertTrue(link.null)
        real_order = uuid.uuid4()
        Order.objects.create(cart=self.cart, total=Decimal("150.00"), supabase_order_id=real_order)

        # Nobody can claim the same real order twice ...
        other = Cart.objects.create(user=self.cashier)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Order.objects.create(cart=other, total=Decimal("20.00"), supabase_order_id=real_order)

        # ... but orders that are not linked yet do not collide with each other.
        Order.objects.create(cart=other, total=Decimal("20.00"))
        third = Cart.objects.create(user=self.cashier)
        Order.objects.create(cart=third, total=Decimal("30.00"))
        self.assertEqual(Order.objects.filter(supabase_order_id__isnull=True).count(), 2)
