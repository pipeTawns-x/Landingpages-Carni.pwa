"""A sale charged at the counter leaves its ticket and its order in Django, and never depends on it.

The store registers the sale; what Django keeps comes after and cannot undo it nor hide it.
"""

from decimal import Decimal, InvalidOperation
from unittest import mock

from django.contrib.auth import get_user_model
from django.db import InterfaceError, OperationalError
from django.urls import reverse

from cart.models import Cart
from order_manager.models import Order
from ventas.models import PanelOrder
from ventas.services import GatewayError
from ventas.tests.support import SalesTestCase, messages_of

SALE = {
    "customer_name": "Ana Ramírez",
    "customer_phone": "444 123 4567",
    "delivery_type": "pickup",
    "channel": "mostrador",
    "payment_method": "efectivo",
    "currency": "MXN",
}


class CounterSaleTests(SalesTestCase):
    def charge(self):
        """Add half a kilo of bistec to the open ticket and process it, through the views."""
        self.client.post(
            reverse("ventas:carrito_agregar", args=[self.store["bistec"].pk]),
            {"mode": "weight", "amount": "500", "unit": "g"},
        )
        self.client.cookies.pop("messages", None)
        return self.client.post(reverse("ventas:procesar"), SALE)

    def test_a_charged_sale_leaves_its_ticket_and_its_order(self):
        response = self.charge()

        sale = PanelOrder.objects.get()
        self.assertRedirects(response, reverse("ventas:pedido_detalle", args=[sale.pk]))
        order = Order.objects.get()
        self.assertEqual((order.supabase_order_id, order.total), (sale.pk, sale.total_mxn))
        self.assertEqual(order.cart.user, get_user_model().objects.get(username=str(self.admin_id)))
        item = order.cart.cartitem_set.get()
        self.assertEqual(
            (item.product_id, item.quantity, item.sale_mode),
            (self.store["bistec"].pk, Decimal("0.500"), "weight"),
        )

    def test_a_failure_to_keep_the_ticket_does_not_undo_the_sale(self):
        # Django does not save the session of an error page: the cart would come back full and the
        # same sale could be charged twice. So no failure gets out, of the database or any other.
        failures = (
            OperationalError("no such table"),
            InterfaceError("the connection is closed"),
            InvalidOperation("a number that does not fit"),
        )
        for sales, failure in enumerate(failures, start=1):
            with (
                self.subTest(failure=type(failure).__name__),
                mock.patch("order_manager.services._create", side_effect=failure),
                self.assertLogs("order_manager.services", level="ERROR"),
            ):
                response = self.charge()

                self.assertEqual(PanelOrder.objects.count(), sales)
                self.assertRegex(response.url, r"^/panel/ventas/pedidos/[0-9a-f-]{36}/$")
                said = [text for _, text in messages_of(response)]
                self.assertEqual(said, ["Pedido registrado."])
                self.assertEqual(self.cart(), [])
        self.assertEqual((Cart.objects.count(), Order.objects.count()), (0, 0))

    def test_a_request_cut_short_while_recording_does_not_bring_the_cart_back(self):
        # A worker that is stopped, or a connection that drops for good, never reaches the point
        # where Django saves the session of the answer.
        with (
            mock.patch("order_manager.services._stored", side_effect=SystemExit(1)),
            self.assertRaises(SystemExit),
        ):
            self.charge()

        self.assertEqual(PanelOrder.objects.count(), 1)
        self.assertEqual(self.cart(), [])

    def test_a_sale_the_store_refuses_leaves_nothing(self):
        self.gateway.errors["create_order_staff"] = GatewayError("insufficient_stock")

        self.charge()

        self.assertEqual((Cart.objects.count(), Order.objects.count()), (0, 0))
        self.assertEqual(len(self.cart()), 1)
