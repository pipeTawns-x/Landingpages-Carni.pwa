"""Who the store buys from: asked for with a purchase, added up in Entradas and named in Historial.

Eduardo, 2026-11-24: «el lunes llega una pierna de puerco de 10 kg, con costo/kg, proveedor y
fecha». The database writes the supplier with the purchase (`set_lot_supplier`) and corrects its
name (`rename_supplier`): supabase/tests/proveedores.sql. Here is what the page asks, sends and
shows.
"""

import re
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.messages import get_messages
from django.db import models
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from panel.inventario import address
from panel.tests import sign_in_as_panel_admin
from ventas.domain import message_for
from ventas.models import PurchaseLot, StockMovement, Supplier
from ventas.services import GatewayError
from ventas.tests.support import FakeGateway, make_store


class SuppliersTestCase(TestCase):
    def setUp(self):
        self.store = make_store()
        sign_in_as_panel_admin(self.client)
        self.gateway = FakeGateway({})
        patcher = mock.patch("ventas.services.get_gateway", return_value=self.gateway)
        patcher.start()
        self.addCleanup(patcher.stop)

    def supplier(self, name):
        row = Supplier(name=name)
        models.Model.save(row)
        return row

    def bought(self, supplier, total, days_ago=1, product="bistec"):
        """A purchase of the store: its lot and the movement that raised the stock."""
        at = timezone.now() - timedelta(days=days_ago)
        lot = PurchaseLot(supplier=supplier, total_cost=Decimal(total), created_at=at)
        models.Model.save(lot)
        StockMovement.objects.create(
            product=self.store[product],
            delta=Decimal("10"),
            reason="purchase",
            lot_id=lot.pk,
            created_at=at,
        )
        return lot

    def page(self, section="entradas", **params):
        response = self.client.get(address(section, **params))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def words(self, html):
        return " ".join(re.sub(r"<[^>]+>", " ", html).split())

    def messages_of(self, response):
        return [str(message) for message in get_messages(response.wsgi_request)]


class AskingTests(SuppliersTestCase):
    def test_both_entries_ask_for_the_supplier_and_suggest_the_known_ones(self):
        self.supplier("Rastro Municipal")
        self.supplier("Carnes del Bajío")

        for task in ("mercancia", "pieza"):
            with self.subTest(task=task):
                html = self.page(registrar=task)

                self.assertIn(f'<label for="{task}_supplier">Proveedor', html)
                field = re.search(r'<input [^>]*name="supplier"[^>]*>', html)[0]
                offered = re.search(
                    r'<datalist id="proveedores-lista">(.*?)</datalist>', html, re.S
                )
                self.assertIn('list="proveedores-lista"', field)
                self.assertNotIn("required", field)
                self.assertEqual(
                    re.findall(r'value="([^"]*)"', offered[1]),
                    ["Carnes del Bajío", "Rastro Municipal"],
                )

    def test_the_supplier_travels_with_the_purchase(self):
        bistec = self.store["bistec"].pk
        self.client.post(
            reverse("panel:compras"),
            {
                "action": "purchase",
                "product": bistec,
                "qty": "10",
                "total_cost": "800",
                "supplier": "  Rastro Municipal ",
            },
        )
        self.client.post(
            reverse("panel:compras"),
            {
                "action": "lot",
                "product": bistec,
                "pieces": "20",
                "piece_weight_kg": "1.8",
                "total_cost": "900",
                "supplier": "Carnes del Bajío",
            },
        )

        self.assertEqual(self.gateway.purchases[0][-1], "Rastro Municipal")
        self.assertEqual(self.gateway.piece_lots[0][-1], "Carnes del Bajío")

    def test_a_purchase_can_go_without_a_supplier(self):
        self.client.post(
            reverse("panel:compras"),
            {
                "action": "purchase",
                "product": self.store["bistec"].pk,
                "qty": "10",
                "total_cost": "800",
            },
        )

        self.assertIsNone(self.gateway.purchases[0][-1])


class ListTests(SuppliersTestCase):
    def test_it_adds_up_the_last_thirty_days_of_each_one_the_most_paid_first(self):
        rastro, bajio = self.supplier("Rastro Municipal"), self.supplier("Carnes del Bajío")
        self.bought(rastro, "1200", days_ago=2)
        self.bought(rastro, "800.50", days_ago=20)
        self.bought(rastro, "9999", days_ago=45)
        self.bought(bajio, "2500", days_ago=5)

        html = self.page()
        rows = re.findall(r"<tr data-proveedor=.*?</tr>", html, re.S)

        self.assertEqual(len(rows), 2)
        self.assertIn("Carnes del Bajío", rows[0])
        self.assertIn("1 compra", self.words(rows[0]))
        self.assertIn("$2,500.00", rows[0])
        self.assertIn("Rastro Municipal", rows[1])
        self.assertIn("2 compras", self.words(rows[1]))
        self.assertIn("$2,000.50", rows[1])

    def test_one_with_no_purchase_this_month_stays_with_its_last_one(self):
        old = self.supplier("Ganadera Potosina")
        lot = self.bought(old, "700", days_ago=60)

        row = re.search(r"<tr data-proveedor=.*?</tr>", self.page(), re.S)[0]

        self.assertIn("0 compras", self.words(row))
        self.assertIn("$0.00", row)
        self.assertIn(f'datetime="{timezone.localtime(lot.created_at).isoformat()}"', row)

    def test_with_no_supplier_yet_there_is_no_empty_list(self):
        self.assertNotIn("A quién le compras", self.page())

    def test_each_one_leads_to_its_purchases(self):
        rastro, bajio = self.supplier("Rastro Municipal"), self.supplier("Carnes del Bajío")
        self.bought(rastro, "1200")
        self.bought(bajio, "2500", product="molida")

        link = address("historial", tipo="entradas", q="Rastro Municipal")
        self.assertIn(link.replace("&", "&amp;"), self.page())
        html = self.client.get(link).content.decode()
        body = re.search(r"<tbody.*?</tbody>", html, re.S)[0]

        self.assertEqual(body.count("<tr"), 1)
        self.assertIn("De Rastro Municipal", self.words(body))

    def test_the_history_is_still_found_by_product(self):
        self.bought(self.supplier("Rastro Municipal"), "1200")
        self.bought(None, "300", product="molida")

        html = self.page("historial", q=self.store["molida"].name)
        body = re.search(r"<tbody.*?</tbody>", html, re.S)[0]

        self.assertEqual(body.count("<tr"), 1)
        self.assertNotIn("De ", self.words(body))


class CorrectingTests(SuppliersTestCase):
    def correct(self, supplier, name):
        return self.client.post(
            reverse("panel:compras"), {"action": "supplier", "supplier": supplier, "name": name}
        )

    def test_a_name_is_corrected_once_for_all_its_purchases(self):
        row = self.supplier("Rastro Municpal")

        response = self.correct(row.pk, " Rastro Municipal ")

        self.assertRedirects(
            response, address("entradas") + "#proveedores", fetch_redirect_response=False
        )
        self.assertEqual(self.gateway.renamed, [(row.pk, "Rastro Municipal")])
        self.assertEqual(self.messages_of(response), ["Nombre corregido: Rastro Municipal."])

    def test_with_the_name_of_another_one_it_says_that_they_are_now_one(self):
        wrong, right = self.supplier("Rastro Municpal"), self.supplier("Rastro Municipal")
        self.gateway.kept_supplier = right.pk

        response = self.correct(wrong.pk, "rastro municipal")

        self.assertEqual(
            self.messages_of(response),
            ["Ya eran el mismo proveedor: sus compras quedaron juntas."],
        )

    def test_a_name_left_empty_or_too_long_is_refused_before_the_store(self):
        row = self.supplier("Rastro Municipal")

        for name in ("", "   ", "x" * 121):
            with self.subTest(name=name[:5]):
                said = self.messages_of(self.correct(row.pk, name))[-1]
                self.assertEqual(said, message_for("invalid_supplier"))
        self.assertEqual(self.gateway.renamed, [])

    def test_one_that_is_gone_is_said_in_words(self):
        self.gateway.errors["rename_supplier"] = GatewayError("supplier_not_found")

        self.assertEqual(
            self.messages_of(self.correct(999, "Rastro")), [message_for("supplier_not_found")]
        )
