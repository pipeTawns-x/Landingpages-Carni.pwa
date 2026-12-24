"""The customer signed up at the counter goes with the open ticket until it is charged."""

import json
import re
from html import unescape

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from clientes.models import Cliente
from ventas.tests.support import SalesTestCase
from ventas.tests.test_mostrador_caja import ORDER, post_json


class TicketCustomerTests(SalesTestCase):
    def setUp(self):
        super().setUp()
        self.sale = reverse("ventas:nueva")
        self.ana = Cliente.objects.create(
            nombre="Ana Ramírez",
            whatsapp="4441234567",
            aviso_aceptado_el=timezone.now(),
            registrado_por=get_user_model().objects.get(username=str(self.admin_id)),
        )

    def choose(self, pk):
        return self.client.post(reverse("ventas:cliente_elegir", args=[pk]))

    def typed(self):
        """The name and the phone the order form shows."""
        html = self.client.get(self.sale).content.decode()
        return tuple(
            re.search(rf'name="{field}"[^>]*value="([^"]*)"', html).group(1)
            for field in ("customer_name", "customer_phone")
        )

    def register(self):
        """What the register (the React island) receives of the page."""
        html = self.client.get(self.sale).content.decode()
        return json.loads(unescape(re.search(r'data-config="([^"]*)"', html).group(1)))

    def test_the_register_can_sign_up_and_starts_with_no_customer(self):
        config = self.register()

        self.assertEqual(config["urls"]["alta"], reverse("clientes:alta"))
        self.assertEqual(config["privacy"], reverse("ventas:privacidad"))
        self.assertIsNone(config["customer"])

    def test_the_register_starts_with_the_customer_on_the_ticket(self):
        self.choose(self.ana.pk)

        self.assertEqual(
            self.register()["customer"], {"name": "Ana Ramírez", "phone": "4441234567"}
        )

    def test_the_customer_leaves_with_a_ticket_charged_in_the_register(self):
        self.choose(self.ana.pk)
        line = {"product_id": self.store["bistec"].pk, "mode": "weight", "amount": "1"}

        response = post_json(
            self.client, "ventas:caja_cobrar", {**ORDER, "lines": [{**line, "unit": "kg"}]}
        )

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(self.register()["customer"])

    def test_a_new_sale_starts_with_no_customer_and_offers_the_sign_up(self):
        response = self.client.get(self.sale)

        self.assertContains(response, f'href="{reverse("clientes:alta")}"')
        self.assertNotContains(response, reverse("ventas:cliente_quitar"))
        self.assertEqual(self.typed(), ("", ""))

    def test_the_chosen_customer_fills_the_order_form(self):
        self.assertRedirects(self.choose(self.ana.pk), self.sale)

        self.assertEqual(self.typed(), ("Ana Ramírez", "4441234567"))
        self.assertContains(self.client.get(self.sale), reverse("ventas:cliente_quitar"))

    def test_a_customer_who_comes_back_is_offered_instead_of_a_dead_end(self):
        typed = {"nombre": "Ana", "whatsapp": "+52 444 123 4567", "aviso": "on"}

        response = self.client.post(reverse("clientes:alta"), typed)

        self.assertContains(response, "Ese WhatsApp ya está registrado.")
        self.assertContains(response, "Ana Ramírez")
        use = reverse("ventas:cliente_elegir", args=[self.ana.pk])
        self.assertContains(response, f'action="{use}"')
        self.assertEqual(Cliente.objects.count(), 1)
        self.client.post(use)
        self.assertEqual(self.typed(), ("Ana Ramírez", "4441234567"))

    def test_a_sign_up_with_another_mistake_offers_nobody(self):
        typed = {"nombre": "", "whatsapp": "444 12", "aviso": "on"}

        response = self.client.post(reverse("clientes:alta"), typed)

        self.assertNotContains(response, "/panel/ventas/cliente/")

    def test_adding_a_product_keeps_the_customer(self):
        self.choose(self.ana.pk)

        self.client.post(
            reverse("ventas:carrito_agregar", args=[self.store["bistec"].pk]),
            {"mode": "weight", "amount": "500", "unit": "g"},
        )

        self.assertEqual(self.typed(), ("Ana Ramírez", "4441234567"))

    def test_the_customer_leaves_with_the_charged_ticket(self):
        self.choose(self.ana.pk)
        self.client.post(
            reverse("ventas:carrito_agregar", args=[self.store["bistec"].pk]),
            {"mode": "weight", "amount": "500", "unit": "g"},
        )
        self.client.post(
            reverse("ventas:procesar"),
            {
                "customer_name": "Ana Ramírez",
                "customer_phone": "4441234567",
                "delivery_type": "pickup",
                "channel": "mostrador",
                "currency": "MXN",
            },
        )

        self.assertEqual(len(self.gateway.orders), 1)
        self.assertEqual(self.typed(), ("", ""))

    def test_the_cashier_can_take_the_customer_off_the_ticket(self):
        self.choose(self.ana.pk)

        self.assertRedirects(self.client.post(reverse("ventas:cliente_quitar")), self.sale)

        self.assertEqual(self.typed(), ("", ""))

    def test_a_customer_that_does_not_exist_is_a_404_and_changes_nothing(self):
        self.choose(self.ana.pk)

        self.assertEqual(self.choose(self.ana.pk + 1).status_code, 404)

        self.assertEqual(self.typed(), ("Ana Ramírez", "4441234567"))

    def test_a_customer_erased_meanwhile_is_not_shown(self):
        self.choose(self.ana.pk)
        self.ana.delete()

        self.assertEqual(self.typed(), ("", ""))

    def test_the_invitation_sends_the_cashier_back_with_the_customer_chosen(self):
        page = self.client.get(reverse("clientes:invitacion", args=[self.ana.pk]))

        action = re.escape(reverse("ventas:cliente_elegir", args=[self.ana.pk]))
        form = re.search(rf'<form method="post" action="{action}">(.*?)</form>', page.text, re.S)
        self.assertIsNotNone(form)
        self.assertIn("csrfmiddlewaretoken", form.group(1))
