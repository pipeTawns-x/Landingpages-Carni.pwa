"""Charging at the counter leaves the sale paid; an order taken by WhatsApp is still to be paid.

Both doors of the counter are tried through the views: the JSON one of the cash register
(`caja_cobrar`) and the plain form (`procesar`). Creating and confirming are one transaction, so
a sale that cannot be confirmed leaves nothing behind.
"""

import json
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.db import OperationalError
from django.urls import reverse
from django.utils import timezone

from cart.models import Cart
from clientes.models import Cliente
from order_manager.models import Order
from ventas import domain
from ventas.models import PanelOrder
from ventas.services import GatewayError, GatewayUnavailable
from ventas.tests.support import SalesTestCase, messages_of

AWARD = "ventas.views.mostrador.award_phone_points"
SALE = {
    "customer_name": "Ana Ramírez",
    "customer_phone": "4441234567",
    "delivery_type": "pickup",
    "delivery_address": "",
    "channel": "mostrador",
    "payment_method": "efectivo",
    "notes": "",
    "currency": "MXN",
}


class ChargeConfirmsTests(SalesTestCase):
    def setUp(self):
        super().setUp()
        self.customer = Cliente.objects.create(
            nombre="Ana Ramírez",
            whatsapp="4441234567",
            aviso_aceptado_el=timezone.now(),
            registrado_por_id=get_user_model().objects.get(username=str(self.admin_id)).pk,
        )
        self.client.post(
            reverse("ventas:carrito_agregar", args=[self.store["bistec"].pk]),
            {"mode": "weight", "amount": "500", "unit": "g"},
        )
        self.client.post(reverse("ventas:cliente_elegir", args=[self.customer.pk]))
        self.client.cookies.pop("messages", None)

    def by_json(self, **changes):
        line = {"product_id": self.store["bistec"].pk, "mode": "weight"}
        line.update(amount="500", unit="g", thickness_in=None, note="")
        return self.client.post(
            reverse("ventas:caja_cobrar"),
            data=json.dumps({"lines": [line], "wants_points": True, **SALE, **changes}),
            content_type="application/json",
        )

    def by_form(self, **changes):
        return self.client.post(reverse("ventas:procesar"), {**SALE, **changes})

    def home(self):
        return self.client.get(reverse("panel:inicio")).context

    def assert_paid(self):
        sale = PanelOrder.objects.get()
        self.assertEqual(sale.status, "confirmed")
        self.assertEqual(self.gateway.moves, [(sale.pk, "confirmed", str(self.admin_id))])
        self.assertEqual((Cart.objects.count(), Order.objects.count()), (1, 1))
        home = self.home()
        self.assertEqual(Decimal(home["hoy"]["total"]), Decimal("100.00"))
        self.assertEqual(home["ahora"]["open"], 1)
        self.assertNotIn("unconfirmed", [entry["key"] for entry in home["ahora"]["attention"]])

    def assert_still_to_be_paid(self):
        self.assertEqual(PanelOrder.objects.get().status, "pending")
        self.assertEqual(self.gateway.moves, [])
        self.assertEqual((Cart.objects.count(), Order.objects.count()), (1, 1))
        home = self.home()
        self.assertEqual(Decimal(home["hoy"]["total"]), Decimal("0"))
        self.assertEqual(home["ahora"]["open"], 0)
        self.assertIn("unconfirmed", [entry["key"] for entry in home["ahora"]["attention"]])

    def assert_nothing_stored(self):
        self.assertFalse(PanelOrder.objects.exists())
        self.assertEqual((Cart.objects.count(), Order.objects.count()), (0, 0))
        self.assertEqual(self.gateway.moves, [])
        self.assertEqual(len(self.cart()), 1)
        self.assertEqual(self.client.session.get("ventas_cliente"), self.customer.pk)

    def test_a_counter_sale_charged_in_the_cash_register_is_paid(self):
        response = self.by_json()

        self.assertEqual(response.status_code, 200)
        self.assertIs(response.json()["ok"], True)
        self.assertIs(response.json()["paid"], True)
        self.assert_paid()

    def test_a_counter_sale_processed_with_the_form_is_paid(self):
        response = self.by_form()

        sale = PanelOrder.objects.get()
        self.assertRedirects(
            response,
            reverse("ventas:pedido_detalle", args=[sale.pk]),
            fetch_redirect_response=False,
        )
        self.assertEqual(messages_of(response), [("success", "Pedido registrado.")])
        self.assertEqual(self.cart(), [])
        self.assert_paid()

    def test_a_whatsapp_order_of_the_cash_register_waits_for_its_payment(self):
        response = self.by_json(channel="whatsapp")

        self.assertEqual(response.status_code, 200)
        self.assertIs(response.json()["ok"], True)
        self.assertIs(response.json()["paid"], False)
        self.assert_still_to_be_paid()

    def test_a_whatsapp_order_of_the_form_waits_for_its_payment(self):
        response = self.by_form(channel="whatsapp")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.cart(), [])
        self.assert_still_to_be_paid()

    def refusals(self):
        """What can go wrong while confirming: (failure, HTTP code of the JSON door, message)."""
        return (
            (
                GatewayError("insufficient_stock"),
                422,
                domain.ERROR_MESSAGES["insufficient_stock"],
            ),
            (GatewayUnavailable(), 503, domain.UNAVAILABLE_MESSAGE),
            # A failure of the connection that no call of the store translated (the commit).
            (OperationalError("the connection is closed"), 503, domain.UNAVAILABLE_MESSAGE),
        )

    def test_a_sale_the_cash_register_cannot_confirm_stores_nothing(self):
        for failure, status, message in self.refusals():
            self.gateway.errors["set_order_status"] = failure
            with self.subTest(failure=type(failure).__name__), mock.patch(AWARD) as award:
                response = self.by_json()

                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json(), {"errors": {"lines": message}})
                award.assert_not_called()
                self.assert_nothing_stored()

    def test_a_sale_the_form_cannot_confirm_stores_nothing(self):
        for failure, _, message in self.refusals():
            self.gateway.errors["set_order_status"] = failure
            with self.subTest(failure=type(failure).__name__):
                response = self.by_form()

                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, "ventas/ventas.html")
                self.assertIn(("error", message), messages_of(response))
                self.assert_nothing_stored()
                self.client.cookies.pop("messages", None)
