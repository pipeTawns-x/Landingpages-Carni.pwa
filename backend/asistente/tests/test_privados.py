"""Passwords, PINs and card numbers: never to the model, never stored, and said so."""

from asistente.models import Alerta, Mensaje
from asistente.tests.support import AssistantTestCase


def stored():
    texts = list(Mensaje.objects.values_list("texto", flat=True))
    return str(texts) + str(list(Alerta.objects.values_list("fragmento", flat=True)))


class SecretTests(AssistantTestCase):
    def test_a_secret_written_in_any_way_is_stopped(self):
        for asked, secret in (
            ("mi contraseña Perro2024xyz no me deja entrar, quiero ribeye", "Perro2024xyz"),
            ("mi contraseña perrito no me deja entrar, quiero ribeye", "perrito"),
            ("la clave de mi cuenta es Gato2024, quiero ribeye", "Gato2024"),
            ("mi tarjeta es 4242, 4242, 4242, 4242 y quiero ribeye", "4242"),
            ("4242.4242.4242.4242 para el ribeye", "4242"),
            ("4242 4242 4242 para el ribeye", "4242"),
            ("4242 4242", "4242"),
            ("mi pin es 4821 y quiero ribeye", "4821"),
            ("mi nip: 4, 8, 2, 1 y quiero ribeye", "4, 8, 2, 1"),
            ("3782 822463 10005", "822463"),
        ):
            with self.subTest(asked=asked):
                Mensaje.objects.all().delete()
                Alerta.objects.all().delete()

                answer = self.said(asked, self.ana)

                self.assertEqual(answer["modo"], "reglas")
                self.assertIn("no escribas", answer["respuesta"].lower())
                self.assertNotIn(secret, answer["mensaje"])
                self.assertNotIn(secret, stored())
                self.assertEqual(self.model.received, [])
                self.assertEqual(Alerta.objects.count(), 1)

    def test_a_secret_split_in_two_messages_is_stopped_and_both_are_covered(self):
        for first, second, secret in (
            ("42424242", "42424242", "42424242"),
            ("la tarjeta termina 424242", "4242424242", "424242"),
            ("mi contraseña es", "Gato2024", "Gato2024"),
        ):
            with self.subTest(first=first, second=second):
                Mensaje.objects.all().delete()
                self.model.server.received.clear()
                self.said(first, self.ana)

                answer = self.said(second, self.ana)

                self.assertIn("no escribas", answer["respuesta"].lower())
                self.assertNotIn(secret, stored())
                self.assertEqual(self.model.received, [])
                self.said("quiero un ribeye", self.ana)
                self.assertNotIn(secret, self.model.received[-1])

    def test_a_phone_is_not_a_card(self):
        for asked in (
            "mi whatsapp es 5214442715470",
            "mi whatsapp es 52 1 444 271 5470",
            "llámenme al +52 1 444 271 5470 o al 444 271 5471",
            "mis números: 4442715470, 4442715471",
            "tengo 100, 200, 300, 400, 500 pesos",
            "mi contraseña no funciona",
            "mi contraseña, ¿cómo la cambio?",
            "¿me olvidé de mi clave, qué hago?",
            "mi número es 4442 715470",
        ):
            with self.subTest(asked=asked):
                Alerta.objects.all().delete()

                self.said(asked, self.ana)

                self.assertEqual(Alerta.objects.count(), 0, asked)

    def test_every_phone_of_13_digits_passes_whatever_its_check_digit(self):
        for last in range(10):
            asked = f"mi whatsapp es 521444271547{last}"
            with self.subTest(asked=asked):
                self.said(asked, self.ana)

                self.assertEqual(Alerta.objects.count(), 0)
