"""One sale from end to end: the half kilo of Ana, a customer who walks in for the first time.

Every step goes through the page the staff uses, and each one starts from what the one before left:
the sign-up at the counter, the sale, its ticket and order, the admin, the chart and the sheet of
the cutting table. Each piece has its own tests; this one says that they are one journey.
"""

import re
from urllib.parse import unquote

from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from clientes.models import Cliente
from order_manager.models import Order
from ventas.models import PanelOrder
from ventas.tests.support import SalesTestCase

NAME = "Ana Ramírez"
WHATSAPP = "4441234567"


class HalfAKiloForAnaTests(SalesTestCase):
    def sign_up(self):
        response = self.client.post(
            reverse("clientes:alta"),
            {"nombre": NAME, "whatsapp": "+52 444 123 4567", "aviso": "on"},
            follow=True,
        )
        customer = Cliente.objects.get()
        invitation = re.search(r'href="(https://wa\.me/[^"]+)"', response.text).group(1)
        self.assertTrue(invitation.startswith(f"https://wa.me/52{WHATSAPP}?text="))
        self.assertIn(reverse("ventas:acceso"), unquote(invitation))
        return customer

    def charge(self, customer):
        """Go back to the sale with the customer, add the half kilo and send the form as it is."""
        self.client.post(reverse("ventas:cliente_elegir", args=[customer.pk]))
        page = self.client.post(
            reverse("ventas:carrito_agregar", args=[self.store["bistec"].pk]),
            {"mode": "weight", "amount": "500", "unit": "g", "note": "En bisteces delgados"},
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

    def test_the_half_kilo_of_ana_goes_through_the_whole_store(self):
        customer = self.sign_up()
        sale = self.charge(customer)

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
        chart = self.client.get(
            reverse("ventas:grafica"), {"dias": "7"}, headers={"x-requested-with": "XMLHttpRequest"}
        )
        [cut] = chart.json()["cortes"]
        self.assertEqual(
            (cut["nombre"], cut["kilos"], cut["pedidos"]), (self.store["bistec"].name, "0.500", 1)
        )
        for personal in ("Ana", WHATSAPP, str(sale.pk)):
            self.assertNotIn(personal, chart.text)

        # The cutting table reads what to cut, for whom and how.
        sheet = self.client.get(reverse("orders:comanda", args=[sale.pk]))
        for text in (NAME, self.store["bistec"].name, "500 g", "En bisteces delgados"):
            self.assertContains(sheet, text)
        self.assertNotContains(sheet, WHATSAPP)
