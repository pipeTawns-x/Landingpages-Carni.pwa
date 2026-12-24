"""One sale from end to end: the half kilo of Ana, a customer who walks in for the first time.

Every step goes through the page the staff uses, and each one starts from what the one before left:
the sign-up at the counter, the sale, its ticket and order, the admin, the chart and the sheet of
the cutting table. Each piece has its own tests; this one says that they are one journey.

The counter has two doors: the register, which is what a browser shows, and the plain forms behind
it, for a browser without JavaScript. The journey is the same through both.
"""

import json
import re
from html import unescape
from urllib.parse import unquote

from django.contrib.auth import get_user_model
from django.db import models
from django.test import Client
from django.urls import reverse

from clientes.models import Cliente
from order_manager.models import Order
from ventas.models import PanelOrder
from ventas.tests.support import SalesTestCase

NAME = "Ana Ramírez"
WHATSAPP = "4441234567"
SIGN_UP = {"nombre": NAME, "whatsapp": "+52 444 123 4567", "aviso": "on"}
NOTE = "En bisteces delgados"
AJAX = {"x-requested-with": "XMLHttpRequest"}


class HalfAKiloForAnaTests(SalesTestCase):
    def assertInvites(self, invitation):
        self.assertTrue(invitation.startswith(f"https://wa.me/52{WHATSAPP}?text="))
        self.assertIn(reverse("ventas:acceso"), unquote(invitation))

    def sale_in_the_register(self):
        """The ticket lives in the browser: the sign-up and the charge are JSON, in one page."""
        page = self.client.get(reverse("ventas:nueva")).text
        config = json.loads(unescape(re.search(r'data-config="([^"]*)"', page).group(1)))
        signed_up = self.client.post(config["urls"]["alta"], SIGN_UP, headers=AJAX)
        self.assertInvites(signed_up.json()["invitation"])
        line = {"product_id": self.store["bistec"].pk, "mode": "weight", "amount": "500"}
        response = self.client.post(
            config["urls"]["cobrar"],
            {
                "lines": [{**line, "unit": "g", "note": NOTE}],
                "customer_name": signed_up.json()["name"],
                "customer_phone": WHATSAPP,
                "delivery_type": "pickup",
                "channel": "mostrador",
                "currency": "MXN",
            },
            content_type="application/json",
        )
        sale = PanelOrder.objects.get()
        detail = reverse("ventas:pedido_detalle", args=[sale.pk])
        self.assertEqual(response.json()["order_url"], detail)
        return sale

    def sale_in_the_plain_pages(self):
        """Sign up, go back to the sale with the customer and send the form as it is."""
        response = self.client.post(reverse("clientes:alta"), SIGN_UP, follow=True)
        self.assertInvites(re.search(r'href="(https://wa\.me/[^"]+)"', response.text).group(1))
        customer = Cliente.objects.get()
        self.client.post(reverse("ventas:cliente_elegir", args=[customer.pk]))
        page = self.client.post(
            reverse("ventas:carrito_agregar", args=[self.store["bistec"].pk]),
            {"mode": "weight", "amount": "500", "unit": "g", "note": NOTE},
            follow=True,
        )
        filled = {
            field: re.search(rf'name="{field}"[^>]*value="([^"]*)"', page.text).group(1)
            for field in ("customer_name", "customer_phone")
        }
        self.assertEqual(filled, {"customer_name": NAME, "customer_phone": WHATSAPP})
        response = self.client.post(
            reverse("ventas:procesar"),
            {**filled, "delivery_type": "pickup", "channel": "mostrador", "currency": "MXN"},
        )
        sale = PanelOrder.objects.get()
        self.assertRedirects(response, reverse("ventas:pedido_detalle", args=[sale.pk]))
        return sale

    def sales_of_the_week(self):
        return self.client.get(reverse("ventas:grafica"), {"por": "dia"}, headers=AJAX)

    def test_the_half_kilo_of_ana_goes_through_the_whole_store(self):
        self.assertGoesThroughTheStore(self.sale_in_the_register())

    def test_it_goes_through_without_javascript_too(self):
        self.assertGoesThroughTheStore(self.sale_in_the_plain_pages())

    def assertGoesThroughTheStore(self, sale):
        customer = Cliente.objects.get()
        # The ticket and the order that the charged sale leaves.
        order = Order.objects.get(supabase_order_id=sale.pk)
        self.assertEqual(order.total, sale.total_mxn)
        self.assertEqual(str(order.cart.cartitem_set.get().quantity), "0.500")

        # The admin shows the three records, and the phone only masked.
        owner = Client()
        owner.force_login(get_user_model().objects.create_superuser("owner"))
        for page, expected in (
            (reverse("admin:order_manager_order_change", args=[order.pk]), str(sale.pk)),
            (reverse("admin:cart_cart_change", args=[order.cart_id]), "0.500"),
            (reverse("admin:clientes_cliente_change", args=[customer.pk]), "•••• 4567"),
            (reverse("admin:ventas_panelorder_change", args=[sale.pk]), "•••• 4567"),
        ):
            with self.subTest(page=page):
                response = owner.get(page)
                self.assertContains(response, expected)
                self.assertNotContains(response, WHATSAPP)

        # The chart counts the half kilo, and does not know whose it is.
        # A sale at the counter starts to count when its payment is confirmed.
        self.assertEqual(self.sales_of_the_week().json()["cortes"], [])
        sale.status = "confirmed"
        # The mirror is read-only for Django: write it the way the database would.
        models.Model.save(sale, update_fields=["status"])
        chart = self.sales_of_the_week()
        [cut] = chart.json()["cortes"]
        self.assertEqual(
            (cut["nombre"], cut["kilos"], cut["pedidos"]), (self.store["bistec"].name, "0.500", 1)
        )
        for personal in ("Ana", WHATSAPP, str(sale.pk)):
            self.assertNotIn(personal, chart.text)

        # The cutting table reads what to cut, for whom and how.
        sheet = self.client.get(reverse("orders:comanda", args=[sale.pk]))
        for text in (NAME, self.store["bistec"].name, "500 g", NOTE):
            self.assertContains(sheet, text)
        self.assertNotContains(sheet, WHATSAPP)
