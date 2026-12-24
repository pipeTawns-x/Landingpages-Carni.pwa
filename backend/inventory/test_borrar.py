"""Deleting a product that was never sold but was received or counted.

The stock ledger keeps it (`stock_movements.product_id` is ON DELETE RESTRICT), so it is switched
off like one with orders. The panel said "tiene pedidos registrados", which was not true: it says
what really keeps it, before and after.
"""

from decimal import Decimal
from unittest import mock

from django.contrib import admin
from django.contrib.messages import get_messages
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils.html import strip_tags

from inventory import services
from inventory.admin import ProductAdmin
from inventory.models import Category, Product
from panel.tests import sign_in_as_panel_admin
from ventas.models import StockMovement


class StockHistoryTests(TestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)
        meat = Category.objects.create(name="Res", slug="res")
        self.product, self.other = (
            Product.objects.create(category=meat, name=name, price_per_kg=Decimal("90"))
            for name in ("Chambarete", "Suadero")
        )
        self.url = reverse("inventory:delete", args=[self.product.pk])

    def receive(self, **fields):
        StockMovement.objects.create(
            **{"product": self.product, "delta": Decimal("5"), "reason": "purchase", **fields}
        )

    def test_a_product_with_stock_history_is_switched_off_and_the_reason_is_the_true_one(self):
        self.receive()

        response = self.client.post(self.url)

        (message,) = get_messages(response.wsgi_request)
        self.assertEqual(
            str(message),
            '"Chambarete" tiene entradas o conteos en el historial, así que se desactivó en lugar '
            "de eliminarse para conservar el historial.",
        )
        self.assertFalse(Product.objects.get(pk=self.product.pk).is_active)

    def test_the_question_says_it_before(self):
        self.receive()

        text = " ".join(strip_tags(self.client.get(self.url).content.decode()).split())

        self.assertIn("tiene entradas o conteos en el historial de inventario", text)
        self.assertIn("Sí, desactivar", text)
        self.assertNotIn("0 pedidos", text)

    def test_the_other_side_of_a_transfer_is_history_too(self):
        self.receive(product=self.other, via_product=self.product, reason="transfer")

        self.assertTrue(services.has_stock_history(self.product))
        self.assertTrue(services.delete_or_deactivate(self.product).deactivated)

    def test_the_django_admin_gives_the_same_reason(self):
        self.receive()
        self.receive(product=self.other)
        request = RequestFactory().post("/")
        said = []
        site_admin = ProductAdmin(Product, admin.site)
        with mock.patch.object(
            site_admin, "message_user", lambda _, text, level: said.append(text)
        ):
            site_admin.delete_model(request, self.product)
            site_admin.delete_queryset(request, Product.objects.filter(pk=self.other.pk))

        for name, text in zip(("Chambarete", "Suadero"), said, strict=True):
            self.assertIn(f'"{name}" tiene entradas o conteos en el historial', text)

    def test_a_product_nobody_touched_is_deleted(self):
        response = self.client.post(self.url)

        (message,) = get_messages(response.wsgi_request)
        self.assertEqual(str(message), '"Chambarete" se eliminó correctamente.')
        self.assertFalse(Product.objects.filter(pk=self.product.pk).exists())

    def test_both_questions_name_the_unit_of_the_price(self):
        for unit, words in (("kg", "Precio por kg"), ("piece", "Precio por pieza")):
            with self.subTest(unit=unit):
                self.product.price_unit = unit
                self.product.save(update_fields=["price_unit"])
                price = reverse("inventory:price", args=[self.product.pk])

                deleting = self.client.get(self.url).content.decode()
                changing = self.client.post(price, {"price": "120"}).content.decode()

                self.assertIn(words, strip_tags(deleting))
                self.assertIn(words, strip_tags(changing))
