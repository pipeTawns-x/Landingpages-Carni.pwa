"""The Inventario forms: plain POST, each through the stock service, back with a message.

Eduardo's rule 4: the admin RECEIVES an amount ("escribe 4, no 9"); setting the stock is only a
physical count, with its reason; every change writes one ledger row in the same transaction.
"""

from decimal import Decimal

from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse

from inventory.models import Category, Product
from panel.inventario import address
from panel.tests import sign_in_as_panel_admin
from ventas.models import StockMovement


class InventarioFormCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        meat = Category.objects.create(name="Res", slug="res")
        cls.arrachera = Product.objects.create(
            category=meat, name="Arrachera", price_per_kg=Decimal("400.00"), stock=Decimal("3.000")
        )
        cls.molida = Product.objects.create(
            category=meat, name="Molida", price_per_kg=Decimal("140.00"), stock=Decimal("1.000")
        )
        cls.pollo = Product.objects.create(
            category=meat,
            name="Pollo entero",
            price_per_kg=Decimal("90.00"),
            price_unit="piece",
            sale_modes=["pieces"],
            stock=Decimal("2"),
        )

    def setUp(self):
        sign_in_as_panel_admin(self.client)

    def post(self, name, data):
        return self.client.post(reverse(name), data)

    def stock(self, product):
        return Product.objects.get(pk=product.pk).stock

    def said(self, response):
        return [(m.level_tag, m.message) for m in get_messages(response.wsgi_request)]


class RecibirTests(InventarioFormCase):
    def test_a_thousand_is_typed_with_its_comma(self):
        before = self.arrachera.stock

        self.post("panel:inv_recibir", {"product_id": self.arrachera.pk, "qty": "1,000"})
        self.arrachera.refresh_from_db()
        self.assertEqual(self.arrachera.stock, before + 1000)

        count = {"product_id": self.arrachera.pk, "qty": "1,250.5", "reason": "Conteo"}
        self.post("panel:inv_conteo", count)
        self.arrachera.refresh_from_db()
        self.assertEqual(self.arrachera.stock, Decimal("1250.5"))

    def test_a_transfer_and_a_cut_take_the_comma_too(self):
        count = {"product_id": self.arrachera.pk, "qty": "2,500", "reason": "Conteo"}
        self.post("panel:inv_conteo", count)
        whole = self.stock(self.pollo)

        self.post(
            "panel:inv_traspasar",
            {
                "from_id": self.arrachera.pk,
                "to_id": self.pollo.pk,
                "qty": "1,000",
                "to_qty": "1,200",
                "reason": "Se acomoda",
            },
        )
        self.assertEqual(self.stock(self.arrachera), Decimal("1500"))
        self.assertEqual(self.stock(self.pollo), whole + 1200)

        self.post(
            "panel:inv_despiece",
            {
                "source_id": self.arrachera.pk,
                "source_qty": "1,050",
                "output_id": self.pollo.pk,
                "output_qty": "1,100",
                "note": "Corte",
            },
        )
        self.assertEqual(self.stock(self.arrachera), Decimal("450"))
        self.assertEqual(self.stock(self.pollo), whole + 2300)

    def test_receiving_4_over_3_gives_7_and_writes_one_movement(self):
        response = self.post(
            "panel:inv_recibir", {"product_id": self.arrachera.pk, "qty": "4", "note": "Rancho"}
        )

        self.assertRedirects(response, reverse("panel:inventario"), fetch_redirect_response=False)
        self.assertEqual(self.stock(self.arrachera), Decimal("7.000"))
        row = StockMovement.objects.get()
        self.assertEqual((row.product_id, row.delta), (self.arrachera.pk, Decimal("4.000")))
        self.assertIn("Rancho", row.note)
        self.assertEqual(self.said(response)[0][0], "success")

    def test_half_a_chicken_is_refused_and_nothing_changes(self):
        response = self.post("panel:inv_recibir", {"product_id": self.pollo.pk, "qty": "2.5"})

        self.assertRedirects(response, reverse("panel:inventario"), fetch_redirect_response=False)
        self.assertEqual(self.stock(self.pollo), Decimal("2"))
        self.assertFalse(StockMovement.objects.exists())
        self.assertEqual(self.said(response)[0][0], "error")

    def test_zero_or_text_is_refused(self):
        for qty in ("0", "-1", "abc", ""):
            with self.subTest(qty=qty):
                self.post("panel:inv_recibir", {"product_id": self.arrachera.pk, "qty": qty})
        self.assertEqual(self.stock(self.arrachera), Decimal("3.000"))
        self.assertFalse(StockMovement.objects.exists())

    def test_only_a_post_and_only_the_admin(self):
        self.assertEqual(self.client.get(reverse("panel:inv_recibir")).status_code, 405)
        anonymous = self.client_class().post(
            reverse("panel:inv_recibir"), {"product_id": self.arrachera.pk, "qty": "1"}
        )
        self.assertEqual(anonymous.status_code, 302)
        self.assertEqual(self.stock(self.arrachera), Decimal("3.000"))


class ConteoTests(InventarioFormCase):
    def test_a_count_sets_the_stock_with_its_reason(self):
        response = self.post(
            "panel:inv_conteo",
            {"product_id": self.arrachera.pk, "qty": "2.500", "reason": "Merma del día"},
        )

        self.assertRedirects(response, reverse("panel:inventario"), fetch_redirect_response=False)
        self.assertEqual(self.stock(self.arrachera), Decimal("2.500"))
        row = StockMovement.objects.get()
        self.assertEqual(row.delta, Decimal("-0.500"))
        self.assertIn("Merma del día", row.note)

    def test_a_count_without_a_reason_is_refused(self):
        response = self.post(
            "panel:inv_conteo", {"product_id": self.arrachera.pk, "qty": "2", "reason": "  "}
        )

        self.assertEqual(self.stock(self.arrachera), Decimal("3.000"))
        self.assertFalse(StockMovement.objects.exists())
        self.assertEqual(self.said(response)[0][0], "error")


class TraspasarTests(InventarioFormCase):
    def test_a_transfer_moves_stock_between_two_products(self):
        response = self.post(
            "panel:inv_traspasar",
            {
                "from_id": self.arrachera.pk,
                "to_id": self.molida.pk,
                "qty": "1",
                "to_qty": "",
                "reason": "Recorte a molida",
            },
        )

        self.assertRedirects(
            response, address("entradas", registrar="traspaso"), fetch_redirect_response=False
        )
        self.assertEqual(self.stock(self.arrachera), Decimal("2.000"))
        self.assertEqual(self.stock(self.molida), Decimal("2.000"))
        self.assertEqual(StockMovement.objects.count(), 2)

    def test_more_than_there_is_is_refused(self):
        response = self.post(
            "panel:inv_traspasar",
            {"from_id": self.molida.pk, "to_id": self.arrachera.pk, "qty": "5", "reason": "x"},
        )

        self.assertEqual(self.stock(self.molida), Decimal("1.000"))
        self.assertFalse(StockMovement.objects.exists())
        self.assertEqual(self.said(response)[0][0], "error")


class DisponibilidadTests(InventarioFormCase):
    """The owner marks a product "sin stock hasta nuevo aviso" or "disponible a partir de HH:MM"
    (20261128000003, `set_product_availability`); the time is its next occurrence in Mexico City."""

    def mark(self, **data):
        return self.post("panel:inv_disponibilidad", {"product_id": self.arrachera.pk, **data})

    def product(self):
        return Product.objects.get(pk=self.arrachera.pk)

    def test_out_until_notice(self):
        response = self.mark(availability="out_until_notice")

        self.assertRedirects(
            response, address("entradas", registrar="disponibilidad"), fetch_redirect_response=False
        )
        self.assertEqual(self.product().availability, "out_until_notice")
        self.assertIsNone(self.product().available_from)
        self.assertEqual(self.said(response)[0][0], "success")

    def test_available_from_a_time_is_its_next_occurrence_in_mexico_city(self):
        from datetime import datetime, timedelta
        from unittest import mock
        from zoneinfo import ZoneInfo

        mexico = ZoneInfo("America/Mexico_City")
        ten_am = datetime(2026, 11, 28, 10, 0, tzinfo=mexico)
        with mock.patch("django.utils.timezone.now", return_value=ten_am):
            self.mark(availability="available_from", available_from="16:30")
            later_today = self.product().available_from
            self.mark(availability="available_from", available_from="08:00")
            tomorrow = self.product().available_from

        self.assertEqual(later_today, datetime(2026, 11, 28, 16, 30, tzinfo=mexico))
        self.assertEqual(tomorrow, datetime(2026, 11, 28, 8, 0, tzinfo=mexico) + timedelta(days=1))
        self.assertEqual(self.product().availability, "available_from")

    def test_available_from_needs_a_valid_time(self):
        for value in ("", "25:00", "7pm"):
            with self.subTest(value=value):
                response = self.mark(availability="available_from", available_from=value)
                self.assertEqual(self.said(response)[0][0], "error")
        self.assertEqual(self.product().availability, "available")

    def test_an_unknown_state_is_refused_and_available_clears_the_time(self):
        self.mark(availability="out_until_notice")
        levels = [level for level, _ in self.said(self.mark(availability="closed"))]
        self.assertIn("error", levels)
        self.assertEqual(self.product().availability, "out_until_notice")

        self.mark(availability="available")

        self.assertEqual(self.product().availability, "available")
        self.assertIsNone(self.product().available_from)

    def test_the_page_shows_the_state_of_each_product(self):
        self.mark(availability="out_until_notice")

        products = {
            p["name"]: p for p in self.client.get(reverse("panel:inventario")).context["products"]
        }

        self.assertEqual(products["Arrachera"]["availability"], "out_until_notice")


class DespieceTests(InventarioFormCase):
    """3 pollos → pechugas, piernas y alitas (20261128000008 `cut_product_stock`): the source
    goes down, each output goes up, one 'cut' movement each, and the note is required."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        meat = cls.arrachera.category
        cls.pechuga = Product.objects.create(
            category=meat, name="Pechuga", price_per_kg=Decimal("160.00"), stock=Decimal("0")
        )
        cls.pierna = Product.objects.create(
            category=meat, name="Pierna de pollo", price_per_kg=Decimal("90.00"), stock=Decimal("1")
        )

    def cut(self, **data):
        base = {
            "source_id": self.pollo.pk,
            "source_qty": "2",
            "output_id": [self.pechuga.pk, self.pierna.pk],
            "output_qty": ["1.200", "0.900"],
            "note": "2 pollos de la mañana",
        }
        return self.post("panel:inv_despiece", {**base, **data})

    def test_the_cut_moves_the_stock_and_writes_one_movement_per_product(self):
        response = self.cut()

        self.assertRedirects(
            response, address("entradas", registrar="despiece"), fetch_redirect_response=False
        )
        self.assertEqual(self.stock(self.pollo), Decimal("0"))
        self.assertEqual(self.stock(self.pechuga), Decimal("1.200"))
        self.assertEqual(self.stock(self.pierna), Decimal("1.900"))
        rows = StockMovement.objects.filter(reason="cut").order_by("product_id")
        self.assertEqual(rows.count(), 3)
        source_row = rows.get(product=self.pollo)
        self.assertEqual((source_row.delta, source_row.via_product_id), (Decimal("-2"), None))
        self.assertEqual(rows.get(product=self.pechuga).via_product_id, self.pollo.pk)
        self.assertTrue(Product.objects.get(pk=self.pechuga.pk).track_stock)

    def test_the_cut_needs_a_note(self):
        response = self.cut(note="   ")

        self.assertEqual(self.said(response)[0][0], "error")
        self.assertEqual(self.stock(self.pollo), Decimal("2"))
        self.assertFalse(StockMovement.objects.exists())

    def test_more_chickens_than_there_are_or_half_a_chicken_is_refused(self):
        for qty in ("3", "1.5"):
            with self.subTest(qty=qty):
                self.cut(source_qty=qty)
        self.assertEqual(self.stock(self.pollo), Decimal("2"))
        self.assertFalse(StockMovement.objects.exists())

    def test_the_same_output_twice_or_the_source_as_output_is_refused(self):
        self.cut(output_id=[self.pechuga.pk, self.pechuga.pk])
        self.cut(output_id=[self.pollo.pk], output_qty=["1"])

        self.assertFalse(StockMovement.objects.exists())

    def test_blank_output_rows_of_the_form_are_ignored(self):
        # The page draws three output rows with no script; an unused one posts "" and "".
        response = self.cut(
            output_id=[self.pechuga.pk, "", ""], output_qty=["1.000", "", ""], source_qty="1"
        )

        self.assertEqual(self.said(response)[0][0], "success")
        self.assertEqual(self.stock(self.pechuga), Decimal("1.000"))
