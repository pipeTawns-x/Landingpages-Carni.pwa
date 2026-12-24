"""The two pages of the sign-up at the counter, as the cashier uses them."""

from datetime import timedelta
from unittest import mock
from urllib.parse import parse_qs, quote, urlsplit

from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from clientes.forms import AltaClienteForm
from clientes.models import Cliente
from clientes.tests.support import CounterTestCase
from ventas.tests.support import without_scene_script

DUPLICATE = "Ese WhatsApp ya está registrado."


def payload(**overrides):
    return {"nombre": "Ana Pérez", "whatsapp": "444 123 4567", "aviso": "on", **overrides}


class AltaViewTests(CounterTestCase):
    url = reverse("clientes:alta")

    def test_the_urls_are_the_ones_of_the_contract(self):
        self.assertEqual(self.url, "/panel/clientes/alta/")
        self.assertEqual(reverse("clientes:invitacion", args=[7]), "/panel/clientes/7/invitacion/")

    def test_get_shows_the_form_with_its_labels_and_the_notice_link(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<label for="id_nombre"')
        self.assertContains(response, '<label for="id_whatsapp"')
        self.assertContains(response, 'for="id_aviso"')
        self.assertContains(response, f'href="{reverse("ventas:privacidad")}"')
        self.assertContains(response, 'inputmode="tel"')
        self.assertContains(response, 'autocomplete="off"')
        self.assertContains(response, "csrfmiddlewaretoken")
        page = without_scene_script(response.content.decode())
        self.assertNotIn("<script", page)
        self.assertNotIn(" style=", page)

    def test_a_good_post_saves_the_customer_and_goes_to_the_invitation(self):
        response = self.client.post(self.url, payload())

        cliente = Cliente.objects.get()
        self.assertRedirects(
            response,
            reverse("clientes:invitacion", args=[cliente.pk]),
            fetch_redirect_response=False,
        )
        self.assertEqual((cliente.nombre, cliente.whatsapp), ("Ana Pérez", "4441234567"))

    def test_the_server_decides_who_registers_and_when_the_notice_was_accepted(self):
        other = self.register(nombre="Otro", whatsapp="4449999999")
        long_ago = (timezone.now() - timedelta(days=900)).isoformat()
        before = timezone.now()

        self.client.post(
            self.url,
            payload(
                registrado_por=other.registrado_por_id + 99,
                aviso_aceptado_el=long_ago,
                creado_el=long_ago,
                pk=1,
                id=1,
            ),
        )

        cliente = Cliente.objects.get(whatsapp="4441234567")
        self.assertEqual(cliente.registrado_por, self.cashier)
        self.assertGreaterEqual(cliente.aviso_aceptado_el, before)
        self.assertGreaterEqual(cliente.creado_el, before)
        self.assertNotEqual(cliente.pk, 1)

    def test_a_bad_post_shows_the_error_tied_to_its_field_and_saves_nothing(self):
        response = self.client.post(self.url, payload(whatsapp="123"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Escribe el WhatsApp a 10 dígitos.")
        self.assertContains(response, 'aria-invalid="true"')
        self.assertContains(response, 'aria-describedby="')
        self.assertContains(response, 'id="id_whatsapp-error"')
        self.assertEqual(Cliente.objects.count(), 0)

    def test_a_missing_notice_saves_nothing(self):
        data = payload()
        del data["aviso"]

        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Cliente.objects.count(), 0)

    def test_a_repeated_number_is_refused_with_its_message(self):
        self.register(whatsapp="4441234567")

        response = self.client.post(self.url, payload(nombre="Otra"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, DUPLICATE)
        self.assertEqual(Cliente.objects.count(), 1)

    def test_two_sign_ups_that_race_for_the_same_number_leave_one_and_the_message(self):
        self.register(whatsapp="4441234567")

        # The check of the form passed for both before either saved: the database decides.
        with mock.patch.object(AltaClienteForm, "validate_unique"):
            response = self.client.post(self.url, payload(nombre="Otra"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, DUPLICATE)
        self.assertContains(response, "Ese número ya es de Ana Pérez.")
        self.assertEqual(Cliente.objects.count(), 1)
        self.assertEqual(Cliente.objects.get().nombre, "Ana Pérez")

    def test_other_methods_are_refused(self):
        for method in ("put", "delete", "patch"):
            with self.subTest(method=method):
                self.assertEqual(getattr(self.client, method)(self.url).status_code, 405)


class AltaFromTheTicketTests(CounterTestCase):
    """The register signs a customer up without leaving its open ticket: same form, JSON answer."""

    url = reverse("clientes:alta")

    def send(self, **overrides):
        ajax = {"x-requested-with": "XMLHttpRequest"}
        return self.client.post(self.url, payload(**overrides), headers=ajax)

    def test_a_good_one_is_saved_and_answers_with_its_invitation(self):
        response = self.send()

        cliente = Cliente.objects.get()
        page = self.client.get(reverse("clientes:invitacion", args=[cliente.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"name": "Ana Pérez", "invitation": page.context["enlace_whatsapp"]},
        )
        self.assertEqual(cliente.registrado_por, self.cashier)

    def test_each_mistake_comes_with_its_field_and_nothing_is_saved(self):
        response = self.send(nombre="", whatsapp="123", aviso="")

        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json(),
            {
                "errors": {
                    "nombre": "Escribe el nombre del cliente.",
                    "whatsapp": "Escribe el WhatsApp a 10 dígitos.",
                    "aviso": "Falta que el cliente acepte el aviso de privacidad.",
                },
                "owner": None,
            },
        )
        self.assertEqual(Cliente.objects.count(), 0)

    def test_a_number_already_registered_says_whose_it_is(self):
        self.register(nombre="Ana Ramírez")

        response = self.send(nombre="Otra")

        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json(), {"errors": {"whatsapp": DUPLICATE}, "owner": "Ana Ramírez"}
        )
        self.assertEqual(Cliente.objects.count(), 1)


class InvitacionViewTests(CounterTestCase):
    def open(self, cliente):
        return self.client.get(reverse("clientes:invitacion", args=[cliente.pk]))

    def test_it_gives_the_message_with_the_absolute_address_of_the_access_page(self):
        cliente = self.register()

        response = self.open(cliente)

        access = "http://testserver" + reverse("ventas:acceso")
        self.assertEqual(response.status_code, 200)
        self.assertIn(access, response.context["mensaje"])
        self.assertContains(response, escape(response.context["mensaje"]))

    def test_the_whatsapp_link_is_encoded_and_opens_in_a_new_safe_tab(self):
        cliente = self.register(nombre="José Ñandú & Hijos", whatsapp="4441234567")

        response = self.open(cliente)

        link = response.context["enlace_whatsapp"]
        self.assertTrue(link.startswith("https://wa.me/524441234567?text="))
        text = link.split("?text=", 1)[1]
        self.assertNotIn("&", text)
        self.assertNotIn(" ", text)
        self.assertIn(quote("José Ñandú & Hijos", safe=""), text)
        decoded = parse_qs(urlsplit(link).query)["text"][0]
        self.assertEqual(decoded, response.context["mensaje"])
        self.assertContains(response, f'href="{link}"')
        self.assertContains(response, 'target="_blank"')
        self.assertContains(response, 'rel="noopener noreferrer"')

    def test_the_page_does_not_print_the_whole_number(self):
        response = self.open(self.register(whatsapp="4441234567"))

        self.assertContains(response, "•••• 4567")
        self.assertNotContains(response, "444 123 4567")
        self.assertNotContains(response, "4441234567</")

    def test_an_unknown_customer_is_a_404(self):
        self.assertEqual(
            self.client.get(reverse("clientes:invitacion", args=[999])).status_code, 404
        )

    def test_only_get_is_allowed(self):
        url = reverse("clientes:invitacion", args=[self.register().pk])

        for method in ("post", "put", "delete"):
            with self.subTest(method=method):
                self.assertEqual(getattr(self.client, method)(url).status_code, 405)
