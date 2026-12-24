"""«Monitoreo del segundo lote».

Eduardo, 2026-12-10: the orders that could not be filled from the stock we had, and had to be
ordered, wait in a block; when the stock is updated those customers move to the kanban by
themselves. The rule lives in `ventas.segundo_lote` and is computed when the page is drawn: it
writes nothing and never changes a status.
"""

import uuid
from datetime import timedelta
from decimal import Decimal

from django.db import models
from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone

from inventory.models import Product
from inventory.stock_support import create_product
from ventas import segundo_lote
from ventas.models import PanelOrder
from ventas.tests.support import SalesTestCase
from ventas.tests.test_tablero_isla import WithViteManifest, board_data


def second_lot_order(product, short, name="Lupita Hernández", hours_ago=2, status="confirmed"):
    """A paid order that fell short of `product` by `short`, written like the database does."""
    created = timezone.now() - timedelta(hours=hours_ago)
    row = PanelOrder(
        order_id=uuid.uuid4(),
        status=status,
        channel="web",
        customer_name=name,
        customer_phone="+52 444 000 0150",
        delivery_type="pickup",
        delivery_address={},
        currency="MXN",
        total_mxn=Decimal("385.00"),
        created_at=created,
        updated_at=created,
        lines=[
            {
                "product_id": product.pk,
                "product_name": product.name,
                "sale_mode": "weight",
                "quantity_kg": "1.500",
                "pieces": None,
                "unit_price": "100.00",
                "discount": "0.00",
                "subtotal": "150.00",
                "note": None,
            }
        ],
        second_batch=True,
        shortfalls=[{"product_id": product.pk, "product_name": product.name, "short_qty": short}],
    )
    models.Model.save(row, force_insert=True)
    return row


class SecondLotRuleTests(SalesTestCase):
    def setUp(self):
        super().setUp()
        self.arrachera = create_product("Arrachera", stock=Decimal("0"), track_stock=True)

    def waiting(self):
        return segundo_lote.monitor().waiting

    def test_an_order_the_stock_does_not_cover_waits_with_what_is_missing_and_how_long(self):
        order = second_lot_order(self.arrachera, "0.750", name="Lupita Hernández", hours_ago=3)

        (row,) = self.waiting()

        self.assertEqual(row.order.pk, order.pk)
        self.assertEqual(row.customer, "Lupita Hernández")
        self.assertEqual([m.text for m in row.missing], ["0.75 kg de Arrachera"])
        self.assertEqual(row.waited.replace("\xa0", " "), "3 horas")

    def test_the_oldest_order_comes_first(self):
        newer = second_lot_order(self.arrachera, "0.500", name="Mariana Cázares", hours_ago=1)
        older = second_lot_order(self.arrachera, "0.500", name="Don Toño Ramírez", hours_ago=9)

        self.assertEqual([row.order.pk for row in self.waiting()], [older.pk, newer.pk])

    def test_an_order_the_updated_stock_covers_leaves_the_block(self):
        order = second_lot_order(self.arrachera, "0.750")
        self.assertEqual(len(self.waiting()), 1)

        Product.objects.filter(pk=self.arrachera.pk).update(stock=Decimal("0.750"))

        monitor = segundo_lote.monitor()
        self.assertEqual(monitor.waiting, [])
        self.assertNotIn(order.pk, monitor.waiting_ids)

    def test_two_orders_cannot_both_claim_the_same_last_kilo(self):
        Product.objects.filter(pk=self.arrachera.pk).update(stock=Decimal("1.000"))
        older = second_lot_order(self.arrachera, "0.800", name="Don Toño Ramírez", hours_ago=5)
        newer = second_lot_order(self.arrachera, "0.800", name="Mariana Cázares", hours_ago=1)

        monitor = segundo_lote.monitor()

        self.assertEqual([row.order.pk for row in monitor.waiting], [newer.pk])
        self.assertNotIn(older.pk, monitor.waiting_ids)

    def test_a_product_marked_out_until_notice_keeps_its_orders_waiting(self):
        Product.objects.filter(pk=self.arrachera.pk).update(
            stock=Decimal("5.000"), availability="out_until_notice"
        )
        second_lot_order(self.arrachera, "0.750")

        self.assertEqual(len(self.waiting()), 1)

    def test_the_source_of_the_product_covers_what_its_own_stock_cannot(self):
        source = create_product("Pierna de Cerdo sin Hueso", stock=Decimal("10.000"))
        Product.objects.filter(pk=self.arrachera.pk).update(source_product=source)
        second_lot_order(self.arrachera, "0.750")

        self.assertEqual(self.waiting(), [])

    def test_only_orders_still_in_pagado_wait(self):
        second_lot_order(self.arrachera, "0.750", status="preparing")
        second_lot_order(self.arrachera, "0.750", status="delivered")

        self.assertEqual(self.waiting(), [])

    def test_an_order_without_the_second_lot_mark_never_waits(self):
        order = second_lot_order(self.arrachera, "0.750")
        models.Model.save(
            PanelOrder(**{**_fields(order), "second_batch": False}), force_update=True
        )

        self.assertEqual(self.waiting(), [])

    def test_computing_it_changes_nothing(self):
        order = second_lot_order(self.arrachera, "0.750")
        stock_before = Product.objects.get(pk=self.arrachera.pk).stock

        segundo_lote.monitor()

        self.assertEqual(PanelOrder.objects.get(pk=order.pk).status, "confirmed")
        self.assertEqual(Product.objects.get(pk=self.arrachera.pk).stock, stock_before)


def _fields(order):
    return {f.attname: getattr(order, f.attname) for f in PanelOrder._meta.concrete_fields}


class MissingTextTests(SimpleTestCase):
    def test_pieces_and_kilos_read_in_their_own_unit(self):
        self.assertEqual(
            segundo_lote.missing_text(Decimal("0.750"), "kg", "Arrachera"), "0.75 kg de Arrachera"
        )
        self.assertEqual(
            segundo_lote.missing_text(Decimal("2.000"), "piece", "Camiseta"), "2 pzas de Camiseta"
        )
        self.assertEqual(
            segundo_lote.missing_text(Decimal("1.000"), "piece", "Camiseta"), "1 pza de Camiseta"
        )


class SecondLotPageTests(WithViteManifest, SalesTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("orders:board")
        self.arrachera = create_product("Arrachera", stock=Decimal("0"), track_stock=True)
        self.rib = create_product("Rib Eye", stock=Decimal("8.000"), track_stock=True)

    def test_a_waiting_order_is_not_on_the_kanban_and_a_covered_one_is(self):
        waits = second_lot_order(self.arrachera, "0.750", name="Lupita Hernández")
        covered = second_lot_order(self.rib, "0.500", name="Mariana Cázares")

        html = self.client.get(self.url).content.decode()
        data = board_data(html)

        pagado = data["columns"][0]["orders"]
        self.assertEqual([card["id"] for card in pagado], [str(covered.pk)])
        self.assertNotIn(f'data-order-card="{waits.pk}"', html)
        self.assertIn(f'data-order-card="{covered.pk}"', html)
