"""The sign-up form: how a WhatsApp may be typed, what is refused and what the server decides."""

from django.test import TestCase
from django.utils import timezone

from clientes.forms import AltaClienteForm
from clientes.tests.support import CounterTestCase

BAD_NUMBER = "Escribe el WhatsApp a 10 dígitos."
DUPLICATE = "Ese WhatsApp ya está registrado."


def data(**overrides):
    return {"nombre": "Ana Pérez", "whatsapp": "4441234567", "aviso": "on", **overrides}


class WhatsappTypingTests(TestCase):
    def test_each_way_of_typing_the_number_is_kept_as_ten_digits(self):
        typed = [
            "4441234567",
            "444 123 4567",
            "444-123-4567",
            "(444) 123-4567",
            "  444 123 4567  ",
            "+52 444 123 4567",
            "+52 (444) 123-4567",
            "52 444 123 4567",
            "524441234567",
            "521 444 123 4567",
            "5214441234567",
            "+521 444 123 4567",
            "444.123.4567",
        ]
        for value in typed:
            with self.subTest(value=value):
                form = AltaClienteForm(data(whatsapp=value))

                self.assertTrue(form.is_valid(), form.errors.as_json())
                self.assertEqual(form.cleaned_data["whatsapp"], "4441234567")

    def test_a_ten_digit_number_that_starts_with_52_is_not_stripped(self):
        form = AltaClienteForm(data(whatsapp="5212345678"))

        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["whatsapp"], "5212345678")

    def test_anything_else_gets_the_ten_digits_message(self):
        wrong = [
            "444123456",
            "44412345678",
            "524441234",
            "5314441234567",
            "444 123 45ab",
            "hola",
            "444123456x",
            "44#4123456",
            "++524441234567",
            # A country code and too few digits: the ten that are left belong to somebody else.
            "+52 444 123 45",
            "+4441234567",
            # Digits of another script look like a number, but they are not the one WhatsApp dials,
            # and they would let the same number be registered twice.
            "٤٤٤١٢٣٤٥٦٧",
            "４４４１２３４５６７",
            "",
        ]
        for value in wrong:
            with self.subTest(value=value):
                form = AltaClienteForm(data(whatsapp=value))

                self.assertFalse(form.is_valid())
                self.assertEqual(form.errors["whatsapp"], [BAD_NUMBER])


class NameAndNoticeTests(TestCase):
    def test_a_name_made_of_spaces_is_refused(self):
        form = AltaClienteForm(data(nombre="     "))

        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors["nombre"], ["Escribe el nombre del cliente."])

    def test_the_name_is_kept_without_the_spaces_around_it(self):
        form = AltaClienteForm(data(nombre="  Ana Pérez  "))

        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["nombre"], "Ana Pérez")

    def test_a_name_over_120_characters_is_refused(self):
        self.assertFalse(AltaClienteForm(data(nombre="a" * 121)).is_valid())

    def test_the_notice_is_required(self):
        payload = data()
        del payload["aviso"]
        form = AltaClienteForm(payload)

        self.assertFalse(form.is_valid())
        self.assertEqual(
            form.errors["aviso"], ["Falta que el cliente acepte el aviso de privacidad."]
        )

    def test_the_form_asks_only_for_what_the_cashier_types(self):
        self.assertEqual(list(AltaClienteForm().fields), ["nombre", "whatsapp", "aviso"])


class DuplicateTests(CounterTestCase):
    def test_a_repeated_number_gets_the_message_whatever_the_way_it_is_typed(self):
        self.register(whatsapp="4441234567")

        form = AltaClienteForm(data(nombre="Otra", whatsapp="+52 444 123 4567"))

        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors["whatsapp"], [DUPLICATE])

    def test_registering_keeps_who_and_when_from_the_server(self):
        form = AltaClienteForm(data())
        self.assertTrue(form.is_valid())
        before = timezone.now()

        cliente = form.registrar(self.cashier)

        self.assertEqual(cliente.registrado_por, self.cashier)
        self.assertGreaterEqual(cliente.aviso_aceptado_el, before)
        self.assertLessEqual(cliente.aviso_aceptado_el, timezone.now())
