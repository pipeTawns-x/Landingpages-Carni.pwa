"""The second-lot monitor writes money like the rest of the panel: «$12,980.00»."""

from decimal import Decimal

from django.db import models
from django.urls import reverse

from inventory.stock_support import create_product
from ventas.tests.support import SalesTestCase
from ventas.tests.test_segundo_lote import second_lot_order
from ventas.tests.test_tablero_isla import WithViteManifest


class MonitorMoneyTests(WithViteManifest, SalesTestCase):
    def test_a_waiting_total_over_a_thousand_is_grouped(self):
        product = create_product("Arrachera", stock=Decimal("0"), track_stock=True)
        order = second_lot_order(product, "0.750")
        order.total_mxn = Decimal("12980.00")
        models.Model.save(order, update_fields=["total_mxn"])

        html = self.client.get(reverse("orders:board")).content.decode()

        block = html.split("data-second-lot-monitor", 1)[1]
        self.assertIn("$12,980.00", block)
        self.assertNotIn("$12980.00", block)
