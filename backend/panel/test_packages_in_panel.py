"""A package in the pages of the panel that work with stock, purchases and costs.

A package has no stock, no purchases and no cost of its own: what is counted, bought and priced are
the cuts it brings. So the pages that say what ran out, what arrived or what has no cost leave it
out, and the ones that sell it or discount it keep it.
"""

import json
from decimal import Decimal

from django.contrib.messages import get_messages
from django.urls import reverse

from inventory import packages
from inventory.models import Category, Product
from panel import metrics
from panel.inventario import address
from panel.test_compras import PurchasesTestCase
from ventas.models import StockMovement


class PackageInPanelTests(PurchasesTestCase):
    @classmethod
    def setUpTestData(cls):
        meats = Category.objects.create(name="Asador", slug="asador")
        cls.rib_eye = Product.objects.create(
            category=meats, name="Rib Eye K", price_per_kg=Decimal("230"), stock=Decimal("7")
        )
        cls.package = Product.objects.create(
            category=meats,
            name="Paquete Uno",
            price_per_kg=Decimal("1225"),
            price_unit=Product.PriceUnit.PACKAGE,
        )
        line = {"product": cls.rib_eye.pk, "amount": "1.5"}
        packages.save_package(cls.package, 10, packages.clean_lines([line]))

    def names_in(self, page, key="products"):
        products = self.client.get(reverse(page)).context[key]
        return {product["name"] for product in products}

    def test_the_home_never_says_a_package_ran_out(self):
        self.assertNotIn("Paquete Uno", {row["name"] for row in metrics.low_stock()})

    def test_a_package_does_not_count_as_a_product_without_cost(self):
        with_it = metrics.products_without_cost()

        self.package.delete()

        self.assertEqual(metrics.products_without_cost(), with_it)

    def test_the_inventory_lists_what_has_stock_of_its_own(self):
        names = self.names_in("panel:inventario")

        self.assertIn("Rib Eye K", names)
        self.assertNotIn("Paquete Uno", names)

    def test_a_package_can_still_be_paused_there(self):
        page = self.client.get(address("entradas", registrar="disponibilidad"))
        self.assertContains(page, "Paquete Uno")

        data = {"product_id": self.package.pk, "availability": "out_until_notice"}
        self.client.post(reverse("panel:inv_disponibilidad"), data)

        self.package.refresh_from_db()
        self.assertEqual(self.package.availability, "out_until_notice")

    def test_a_package_cannot_be_received_nor_counted(self):
        for page in ("panel:inv_recibir", "panel:inv_conteo"):
            with self.subTest(page=page):
                data = {"product_id": self.package.pk, "qty": "4", "reason": "Conteo"}
                response = self.client.post(reverse(page), data)

                level = [message.level_tag for message in get_messages(response.wsgi_request)]
                self.assertEqual(level[-1:], ["error"])
        self.package.refresh_from_db()
        self.assertEqual((self.package.stock, StockMovement.objects.count()), (Decimal("0"), 0))

    def test_the_stock_list_leaves_it_out(self):
        products = json.loads(self.client.get(reverse("panel:stock")).content)["products"]
        names = {product["name"] for product in products}

        self.assertIn("Rib Eye K", names)
        self.assertNotIn("Paquete Uno", names)

    def test_a_package_is_not_something_the_store_buys(self):
        html = self.client.get(address("entradas")).content.decode()

        self.assertIn("Rib Eye K", html)
        self.assertNotIn("Paquete Uno", html)

    def test_a_package_can_still_be_discounted(self):
        self.assertContains(self.client.get(address("descuentos")), "Paquete Uno")
