"""T14 (S19.7, A8): stock per product in the panel, with a reason, and transfers between products.

Eduardo: "voy a poder modificar cuánto tengo de tal producto, cuánto tengo de tal otro producto,
cuánto voy a cambiar de este producto a otro producto." The products and their stock are the
real ones of supabase/seed.sql (`inventory.stock_support`). Every view needs a panel admin; the
writes are POST with CSRF; the rules are `inventory.stock.plan_change` / `plan_transfer`.
"""

from decimal import Decimal
from unittest import mock

from django.test import Client, TestCase
from django.urls import reverse

from inventory.models import Product
from inventory.stock_support import create_product
from panel.access import PANEL_SESSION_KEY
from panel.tests import sign_in_as_panel_admin
from ventas.models import StockMovement


class StockCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.diezmillo = create_product("Diezmillo")  # 60 kg
        cls.molida = create_product("Molida de Res Especial")  # 100 kg
        cls.gorra = create_product("Gorra Bordada")  # 40 pieces

    def setUp(self):
        sign_in_as_panel_admin(self.client)
        self.staff = self.client.session[PANEL_SESSION_KEY]

    def stock_of(self, product):
        return Product.objects.get(pk=product.pk).stock

    def adjust(self, product, mode, qty, reason="Conteo del lunes", client=None):
        return (client or self.client).post(
            reverse("panel:stock_ajustar"),
            {"product_id": product.pk, "mode": mode, "qty": qty, "reason": reason},
        )

    def transfer(self, source, target, qty, to_qty="", reason="Molí diezmillo"):
        return self.client.post(
            reverse("panel:stock_traspasar"),
            {
                "from_id": source.pk,
                "to_id": target.pk,
                "qty": qty,
                "to_qty": to_qty,
                "reason": reason,
            },
        )


class GuardTests(StockCase):
    def test_every_view_needs_a_panel_admin(self):
        anonymous = Client()
        for name, method in (
            ("panel:stock", "get"),
            ("panel:stock_movimientos", "get"),
            ("panel:stock_ajustar", "post"),
            ("panel:stock_traspasar", "post"),
        ):
            with self.subTest(name=name):
                response = getattr(anonymous, method)(reverse(name))
                self.assertRedirects(
                    response, reverse("panel:acceso"), fetch_redirect_response=False
                )
        self.assertFalse(StockMovement.objects.exists())

    def test_writes_need_csrf_and_post(self):
        strict = Client(enforce_csrf_checks=True)
        sign_in_as_panel_admin(strict)

        response = self.adjust(self.diezmillo, "add", "1", client=strict)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.stock_of(self.diezmillo), Decimal("60.000"))
        self.assertEqual(self.client.get(reverse("panel:stock_ajustar")).status_code, 405)
        self.assertEqual(self.client.get(reverse("panel:stock_traspasar")).status_code, 405)


class ListTests(StockCase):
    def test_the_list_gives_each_product_its_stock_and_unit(self):
        response = self.client.get(reverse("panel:stock"))

        self.assertEqual(response.status_code, 200)
        rows = {row["name"]: row for row in response.json()["products"]}
        self.assertEqual(rows["Diezmillo"]["stock"], "60.000")
        self.assertEqual(rows["Diezmillo"]["unit"], "kg")
        self.assertEqual(rows["Gorra Bordada"]["unit"], "piece")
        self.assertEqual(rows["Gorra Bordada"]["id"], self.gorra.pk)


class AdjustTests(StockCase):
    def test_a_count_sets_the_stock_and_writes_the_reason_and_who(self):
        response = self.adjust(self.diezmillo, "set", "55.5")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"product_id": self.diezmillo.pk, "stock": "55.500"})
        self.assertEqual(self.stock_of(self.diezmillo), Decimal("55.500"))
        movement = StockMovement.objects.get()
        self.assertEqual(movement.delta, Decimal("-4.500"))
        self.assertEqual(movement.reason, "adjustment")
        self.assertEqual(movement.note, "Conteo del lunes")
        self.assertEqual(movement.staff_ref, self.staff)

    def test_add_and_remove(self):
        self.adjust(self.diezmillo, "add", "2")
        self.adjust(self.diezmillo, "remove", "0.5")

        self.assertEqual(self.stock_of(self.diezmillo), Decimal("61.500"))
        self.assertEqual(StockMovement.objects.count(), 2)

    def test_refusals_change_nothing(self):
        cases = (
            (self.diezmillo, "remove", "60.001", "Merma", "insufficient_stock"),
            (self.diezmillo, "add", "1", "   ", "reason_required"),
            (self.gorra, "add", "1.5", "Llegaron", "invalid_amount"),
            (self.diezmillo, "add", "1e3", "Llegaron", "invalid_amount"),
            (self.diezmillo, "move", "1", "Llegaron", "invalid_amount"),
        )
        for product, mode, qty, reason, code in cases:
            with self.subTest(code=code, qty=qty, mode=mode):
                response = self.adjust(product, mode, qty, reason)

                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["code"], code)
                self.assertTrue(response.json()["error"])
        self.assertEqual(self.stock_of(self.diezmillo), Decimal("60.000"))
        self.assertFalse(StockMovement.objects.exists())

    def test_an_unknown_product_is_404(self):
        response = self.client.post(
            reverse("panel:stock_ajustar"),
            {"product_id": "999999", "mode": "add", "qty": "1", "reason": "x"},
        )
        self.assertEqual(response.status_code, 404)


class TransferTests(StockCase):
    def test_the_same_unit_moves_the_same_quantity_with_two_paired_rows(self):
        response = self.transfer(self.diezmillo, self.molida, "5")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "from": {"product_id": self.diezmillo.pk, "stock": "55.000"},
                "to": {"product_id": self.molida.pk, "stock": "105.000"},
            },
        )
        out, arriving = StockMovement.objects.order_by("delta")
        self.assertEqual((out.product_id, out.delta), (self.diezmillo.pk, Decimal("-5.000")))
        self.assertEqual((arriving.product_id, arriving.delta), (self.molida.pk, Decimal("5.000")))
        self.assertEqual(out.via_product_id, self.molida.pk)
        self.assertEqual(arriving.via_product_id, self.diezmillo.pk)
        self.assertEqual({out.reason, arriving.reason}, {"transfer"})

    def test_across_units_the_person_says_what_arrives(self):
        refused = self.transfer(self.diezmillo, self.gorra, "1")
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(refused.json()["code"], "unit_mismatch")

        response = self.transfer(self.diezmillo, self.gorra, "1", to_qty="4")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.stock_of(self.diezmillo), Decimal("59.000"))
        self.assertEqual(self.stock_of(self.gorra), Decimal("44.000"))

    def test_refusals_change_nothing(self):
        for source, target, qty, code in (
            (self.diezmillo, self.diezmillo, "1", "same_product"),
            (self.diezmillo, self.molida, "60.001", "insufficient_stock"),
            (self.diezmillo, self.molida, "0", "invalid_amount"),
        ):
            with self.subTest(code=code):
                response = self.transfer(source, target, qty)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["code"], code)
        self.assertEqual(self.stock_of(self.diezmillo), Decimal("60.000"))
        self.assertFalse(StockMovement.objects.exists())


class MovementsTests(StockCase):
    def test_newest_first_and_by_product(self):
        self.adjust(self.diezmillo, "add", "1")
        self.transfer(self.molida, self.diezmillo, "2")

        everything = self.client.get(reverse("panel:stock_movimientos")).json()["movements"]
        only = self.client.get(
            reverse("panel:stock_movimientos"), {"product_id": self.molida.pk}
        ).json()["movements"]

        self.assertEqual(len(everything), 3)
        self.assertEqual(everything[-1]["reason"], "adjustment")
        self.assertEqual(everything[-1]["delta"], "1.000")
        self.assertEqual(everything[-1]["product_name"], "Diezmillo")
        self.assertEqual([m["delta"] for m in only], ["-2.000"])
        self.assertEqual(only[0]["via_product_id"], self.diezmillo.pk)

    def test_a_bad_filter_is_ignored_and_the_limit_is_bounded(self):
        response = self.client.get(
            reverse("panel:stock_movimientos"), {"product_id": "x", "limit": "100000"}
        )
        self.assertEqual(response.status_code, 200)


class PostgresDoorTests(StockCase):
    """On PostgreSQL the `django` role cannot write the ledger: the SQL functions do it."""

    def test_the_views_call_the_security_definer_functions(self):
        gateway = mock.Mock()
        gateway.change_product_stock.return_value = Decimal("61.000")
        gateway.transfer_product_stock.return_value = {
            "from_product_id": self.diezmillo.pk,
            "from_stock": "55.000",
            "to_product_id": self.molida.pk,
            "to_stock": "105.000",
        }
        with (
            mock.patch("inventory.stock.connection") as connection,
            mock.patch("ventas.services.get_gateway", return_value=gateway),
        ):
            connection.vendor = "postgresql"
            adjusted = self.adjust(self.diezmillo, "add", "1")
            moved = self.transfer(self.diezmillo, self.molida, "5")

        self.assertEqual(adjusted.json()["stock"], "61.000")
        gateway.change_product_stock.assert_called_once_with(
            self.diezmillo.pk, "add", Decimal("1.000"), "Conteo del lunes", self.staff
        )
        gateway.transfer_product_stock.assert_called_once_with(
            self.diezmillo.pk, self.molida.pk, Decimal("5.000"), None, "Molí diezmillo", self.staff
        )
        self.assertEqual(moved.json()["to"]["stock"], "105.000")
        self.assertFalse(StockMovement.objects.exists())
