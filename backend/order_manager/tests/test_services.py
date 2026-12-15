"""order_manager.services.record_counter_order: the ticket and order a sale leaves in Django.

The sale itself is already in the store (`ventas.models.PanelOrder`); these tests start from that
row, made by the double of the gateway, and check what Django keeps of it.
"""

import datetime
import uuid
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.db import DatabaseError, models
from django.utils import timezone

from cart.models import Cart, CartItem
from order_manager import services
from order_manager.models import Order
from ventas.models import PanelOrder
from ventas.tests.support import SalesTestCase

CUSTOMER = "Ana Ramírez"


def raw_order(lines):
    """A stored order with exactly these lines, written the way the database would."""
    row = PanelOrder(
        order_id=uuid.uuid4(),
        status="pending",
        channel="mostrador",
        customer_name=CUSTOMER,
        customer_phone="4441234567",
        delivery_type="pickup",
        currency="MXN",
        total_mxn=Decimal("80.00"),
        created_at=timezone.now() - datetime.timedelta(minutes=5),
        lines=lines,
    )
    models.Model.save(row, force_insert=True)
    return row.pk


def line(product_id, quantity_kg="0.500", pieces=None, sale_mode="weight"):
    return {
        "product_id": product_id,
        "product_name": "x",
        "sale_mode": sale_mode,
        "quantity_kg": quantity_kg,
        "pieces": pieces,
        "unit_price": "200.00",
        "discount": "0.00",
        "subtotal": "100.00",
        "note": None,
    }


class RecordCounterOrderTests(SalesTestCase):
    def setUp(self):
        super().setUp()
        self.cashier = get_user_model().objects.create_user("cajero")

    def test_a_quantity_that_is_not_a_number_loses_its_line_and_not_the_ticket(self):
        sale = raw_order([line(1, "NaN"), line(2, "Infinity"), line(3, "0.500")])

        with self.assertLogs("order_manager.services", level="WARNING"):
            order = services.record_counter_order(cashier=self.cashier, order_id=sale)

        self.assertIsNotNone(order)
        self.assertEqual(order.cart.cartitem_set.get().product_id, 3)

    def sell(self, *items):
        return self.gateway.create_order_staff(
            items=list(items),
            customer_name=CUSTOMER,
            customer_phone="4441234567",
            delivery_type="pickup",
            delivery_address={},
            notes=None,
            channel="mostrador",
            currency="MXN",
            payment_method="cash",
            staff_ref="staff-1",
        )

    def test_a_counter_sale_leaves_a_ticket_its_lines_and_an_order(self):
        bistec, molida, camiseta = (self.store[key].pk for key in ("bistec", "molida", "camiseta"))
        order_id = self.sell(
            {"product_id": bistec, "mode": "money", "amount": "100"},
            {"product_id": molida, "mode": "weight", "amount": "1.5", "unit": "kg"},
            {"product_id": camiseta, "mode": "pieces", "amount": "2"},
        )

        order = services.record_counter_order(cashier=self.cashier, order_id=order_id)

        self.assertEqual(order.supabase_order_id, order_id)
        self.assertEqual(order.total, PanelOrder.objects.get(pk=order_id).total_mxn)
        self.assertEqual(order.cart.user, self.cashier)
        self.assertEqual(
            list(order.cart.cartitem_set.values_list("product_id", "quantity", "sale_mode")),
            [
                (bistec, Decimal("0.500"), "money"),
                (molida, Decimal("1.500"), "weight"),
                (camiseta, Decimal("2.000"), "pieces"),
            ],
        )
        self.assertEqual((Cart.objects.count(), Order.objects.count()), (1, 1))

    def test_a_second_call_returns_the_same_order_and_creates_nothing(self):
        order_id = self.sell(
            {"product_id": self.store["bistec"].pk, "mode": "money", "amount": "100"}
        )

        first = services.record_counter_order(cashier=self.cashier, order_id=order_id)
        second = services.record_counter_order(cashier=self.cashier, order_id=order_id)

        self.assertEqual(second.pk, first.pk)
        self.assertEqual(
            (Cart.objects.count(), CartItem.objects.count(), Order.objects.count()), (1, 1, 1)
        )

    def test_when_two_calls_race_the_unique_constraint_decides_and_the_stored_row_comes_back(self):
        order_id = self.sell(
            {"product_id": self.store["bistec"].pk, "mode": "money", "amount": "100"}
        )
        stored = services.record_counter_order(cashier=self.cashier, order_id=order_id)
        real_lookup = services._stored
        # The first look finds nothing, as when the other call has not committed yet.
        with mock.patch.object(services, "_stored", side_effect=[None, real_lookup(order_id)]):
            raced = services.record_counter_order(cashier=self.cashier, order_id=order_id)

        self.assertEqual(raced.pk, stored.pk)
        self.assertEqual((Cart.objects.count(), Order.objects.count()), (1, 1))

    def test_a_line_without_an_integer_product_or_a_positive_quantity_is_skipped_and_logged(self):
        good = self.store["bistec"].pk
        order_id = raw_order(
            [
                line(None),
                line("7"),
                line(True),
                line(good + 1, quantity_kg="0.000"),
                line(good + 2, quantity_kg="abc"),
                line(good + 3, quantity_kg="0.600", pieces=0, sale_mode="pieces"),
                line(good, quantity_kg="0.500"),
            ]
        )

        with self.assertLogs("order_manager.services", level="WARNING") as logged:
            order = services.record_counter_order(cashier=self.cashier, order_id=order_id)

        self.assertEqual(
            list(order.cart.cartitem_set.values_list("product_id", "quantity")),
            [(good, Decimal("0.500"))],
        )
        output = "\n".join(logged.output)
        for number in range(1, 7):
            self.assertIn(f"line {number} ", output)
        self.assertNotIn(CUSTOMER, output)
        self.assertNotIn("4441234567", output)

    def test_the_same_product_twice_makes_one_line_with_both_quantities(self):
        good = self.store["bistec"].pk
        order_id = raw_order([line(good, "0.500"), line(good, "0.250")])

        order = services.record_counter_order(cashier=self.cashier, order_id=order_id)

        self.assertEqual(
            list(order.cart.cartitem_set.values_list("product_id", "quantity")),
            [(good, Decimal("0.750"))],
        )

    def test_a_database_error_is_logged_and_the_sale_is_not_lost_nor_turned_into_an_error(self):
        order_id = self.sell(
            {"product_id": self.store["bistec"].pk, "mode": "money", "amount": "100"}
        )

        with (
            mock.patch.object(Cart.objects, "create", side_effect=DatabaseError("no such table")),
            self.assertLogs("order_manager.services", level="ERROR"),
        ):
            result = services.record_counter_order(cashier=self.cashier, order_id=order_id)

        self.assertIsNone(result)
        self.assertEqual((Cart.objects.count(), Order.objects.count()), (0, 0))
        self.assertTrue(PanelOrder.objects.filter(pk=order_id).exists())

    def test_an_order_that_does_not_exist_returns_none(self):
        with self.assertLogs("order_manager.services", level="WARNING"):
            result = services.record_counter_order(cashier=self.cashier, order_id=uuid.uuid4())

        self.assertIsNone(result)
        self.assertEqual((Cart.objects.count(), Order.objects.count()), (0, 0))
