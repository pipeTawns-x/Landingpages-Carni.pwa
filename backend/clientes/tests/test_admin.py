"""The admin window on the customers: it never shows a whole number and adds nothing."""

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.test import RequestFactory
from django.urls import reverse

from clientes.admin import ClienteAdmin
from clientes.models import Cliente
from clientes.tests.support import CounterTestCase


class ClienteAdminTests(CounterTestCase):
    def setUp(self):
        super().setUp()
        self.staff = get_user_model().objects.create_superuser("staff", password="x" * 20)
        self.client.force_login(self.staff)
        self.model_admin = admin.site._registry[Cliente]

    def test_the_customer_is_registered_in_the_admin(self):
        self.assertIsInstance(self.model_admin, ClienteAdmin)

    def test_the_number_cannot_be_guessed_from_the_address_bar(self):
        # `?whatsapp__startswith=4` would give it away one digit at a time.
        self.register(nombre="Ana Pérez", whatsapp="4441234567")
        changelist = reverse("admin:clientes_cliente_changelist")

        for lookup in ("whatsapp", "whatsapp__startswith", "whatsapp__regex"):
            with self.subTest(lookup=lookup):
                self.assertEqual(self.client.get(changelist, {lookup: "4"}).status_code, 400)

    def test_the_list_never_shows_the_whole_number(self):
        self.register(nombre="Ana Pérez", whatsapp="4441234567")

        response = self.client.get(reverse("admin:clientes_cliente_changelist"))

        self.assertContains(response, "Ana Pérez")
        self.assertContains(response, "•••• 4567")
        self.assertNotContains(response, "4441234567")
        self.assertNotContains(response, "444 123 4567")

    def test_the_page_of_a_customer_never_shows_the_whole_number_and_cannot_change_it(self):
        cliente = self.register(whatsapp="4441234567")

        response = self.client.get(reverse("admin:clientes_cliente_change", args=[cliente.pk]))

        self.assertContains(response, "•••• 4567")
        self.assertNotContains(response, "4441234567")
        self.assertNotContains(response, 'name="whatsapp"')
        self.assertNotContains(response, 'name="nombre"')

    def test_nothing_is_added_or_changed_there_but_deleting_stays_possible(self):
        request = RequestFactory().get("/")
        request.user = self.staff
        cliente = self.register()

        self.assertFalse(self.model_admin.has_add_permission(request))
        self.assertFalse(self.model_admin.has_change_permission(request, cliente))
        self.assertTrue(self.model_admin.has_delete_permission(request, cliente))

    def test_the_admin_cannot_post_a_new_customer(self):
        response = self.client.post(
            reverse("admin:clientes_cliente_add"),
            {"nombre": "X", "whatsapp": "4441234567"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(Cliente.objects.count(), 0)

    def test_search_is_by_name(self):
        self.register(nombre="Ana Pérez", whatsapp="4441111111")
        self.register(nombre="Luis Mora", whatsapp="4442222222")

        response = self.client.get(reverse("admin:clientes_cliente_changelist"), {"q": "Luis"})

        self.assertContains(response, "Luis Mora")
        self.assertNotContains(response, "Ana Pérez")
        self.assertEqual(self.model_admin.search_fields, ("nombre",))

    def test_deleting_through_the_admin_works(self):
        cliente = self.register()

        response = self.client.post(
            reverse("admin:clientes_cliente_delete", args=[cliente.pk]), {"post": "yes"}
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Cliente.objects.count(), 0)
