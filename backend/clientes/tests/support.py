"""What the tests of `clientes` share: a panel admin signed in and a customer already registered."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from clientes.models import Cliente
from panel.tests import sign_in_as_panel_admin


class CounterTestCase(TestCase):
    """A panel admin signed in at the counter."""

    def setUp(self):
        self.admin_id = sign_in_as_panel_admin(self.client)
        self.cashier = get_user_model().objects.get(username=str(self.admin_id))

    def register(self, nombre="Ana Pérez", whatsapp="4441234567"):
        return Cliente.objects.create(
            nombre=nombre,
            whatsapp=whatsapp,
            aviso_aceptado_el=timezone.now(),
            registrado_por=self.cashier,
        )
