"""The customer record: what the database itself refuses and what `__str__` keeps out of logs."""

from django.db import IntegrityError, transaction
from django.utils import timezone

from clientes.models import Cliente
from clientes.tests.support import CounterTestCase


class ClienteModelTests(CounterTestCase):
    def test_a_repeated_whatsapp_is_refused_by_the_database(self):
        self.register(whatsapp="4441234567")

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.register(nombre="Otra", whatsapp="4441234567")

    def test_the_database_refuses_a_whatsapp_that_is_not_ten_digits(self):
        for value in ("444123456", "44412345678", "44412345ab", "+524441234567", ""):
            with self.subTest(value=value), self.assertRaises(IntegrityError), transaction.atomic():
                Cliente.objects.create(
                    nombre="Ana",
                    whatsapp=value,
                    aviso_aceptado_el=timezone.now(),
                    registrado_por=self.cashier,
                )

    def test_the_newest_customer_comes_first(self):
        first = self.register(nombre="Primera", whatsapp="4441111111")
        second = self.register(nombre="Segunda", whatsapp="4442222222")

        self.assertEqual(list(Cliente.objects.all()), [second, first])

    def test_str_carries_neither_the_name_nor_the_phone(self):
        cliente = self.register(nombre="Ana Pérez", whatsapp="4441234567")

        self.assertNotIn("Ana", str(cliente))
        self.assertNotIn("4567", str(cliente))
        self.assertIn(str(cliente.pk), str(cliente))
