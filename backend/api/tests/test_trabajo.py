"""`/api/v1/trabajo/pedidos/`: the orders given to whoever asks, with no money in them."""

import json
import uuid

from django.test import TestCase
from rest_framework.test import APIClient

from api.tests.test_cuenta import make_account, make_order, with_key
from cuentas import equipo
from panel.models import Profile
from panel.tests import insert_profile
from ventas.models import OrderAssignment, PanelOrder

URL = "/api/v1/trabajo/pedidos/"
BETO = uuid.UUID("00000000-0000-4000-8000-00000000b001")
LOLA = uuid.UUID("00000000-0000-4000-8000-00000000b002")
ANA = uuid.UUID("00000000-0000-4000-8000-00000000a001")


def given(worker, **order):
    order_id = make_order(**order)
    equipo.asignar(PanelOrder.objects.get(pk=order_id), worker)
    return order_id


class WorkTests(TestCase):
    def setUp(self):
        make_account(BETO, "Beto Salas")
        self.beto = equipo.agregar(BETO, "Beto")
        self.lola = equipo.agregar(LOLA, "Lola")

    def ask(self, account=BETO):
        return with_key(account).get(URL)

    def ids(self, response):
        return [order["id"] for order in response.json()["pedidos"]]

    def test_it_lists_the_active_orders_given_to_whoever_asks(self):
        mine = given(self.beto, status="preparing", kilos="2.000")
        given(self.lola, status="preparing")
        make_order(status="confirmed")  # nobody has it

        response = self.ask()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(self.ids(response), [str(mine)])
        order = response.json()["pedidos"][0]
        self.assertEqual(
            set(order), {"id", "folio", "estado", "entrega", "tipo", "articulos", "telefono"}
        )
        self.assertEqual(order["folio"], str(mine)[:8])
        self.assertEqual(order["estado"], "En preparación")
        self.assertEqual(order["tipo"], "Recoger en tienda")
        self.assertEqual(order["articulos"], ["2 kg Arrachera"])
        self.assertRegex(order["entrega"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")

    def test_it_carries_no_money_and_the_phone_is_masked(self):
        given(self.beto, status="confirmed", total="987.65", phone="+52 444 123 45 67")

        response = self.ask()

        self.assertEqual(response.json()["pedidos"][0]["telefono"], "********67")
        text = json.dumps(response.json())
        for hidden in ("987", "4441234567", "123 45", "total", "precio", "importe"):
            self.assertNotIn(hidden, text)

    def test_the_orders_that_are_due_first_come_first(self):
        late = given(self.beto, status="ready", days_ago=2)
        new = given(self.beto, status="confirmed")

        self.assertEqual(self.ids(self.ask()), [str(late), str(new)])

    def test_a_delivered_or_cancelled_order_is_not_work_any_more(self):
        for status in ("delivered", "cancelled"):
            given(self.beto, status=status)
        released = given(self.beto, status="preparing")
        OrderAssignment.objects.filter(order_id=released).update(released_at="2026-12-29T00:00Z")

        self.assertEqual(self.ids(self.ask()), [])

    def test_whoever_does_not_work_here_gets_403(self):
        make_account(ANA, "Ana Ruiz")
        admin = uuid.uuid4()
        insert_profile(admin, Profile.ADMIN)
        equipo.quitar(self.lola.pk)

        for account in (ANA, admin, LOLA):
            response = self.ask(account)
            self.assertEqual(response.status_code, 403, account)
            self.assertEqual(response.json(), {"detail": "Esto es de quien trabaja en la tienda."})
        # With no account at all the answer is the one of the other account routes.
        self.assertEqual(APIClient().get(URL).status_code, 401)

    def test_it_only_reads(self):
        response = with_key(BETO).post(URL, {}, format="json")

        self.assertEqual(response.status_code, 405)
