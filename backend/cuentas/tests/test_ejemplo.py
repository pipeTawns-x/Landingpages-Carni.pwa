"""The sample accounts of the example store and the key Postman uses with them."""

import copy
import re
import uuid
from decimal import Decimal
from io import StringIO
from pathlib import Path

from django.conf import settings
from django.core.management import CommandError, call_command
from django.db import models
from django.test import TestCase, override_settings
from django.urls import Resolver404, resolve
from django.utils import timezone
from rest_framework.test import APIClient

from cuentas import bloqueo
from cuentas.ejemplo import CUENTAS, sembrar_cuentas
from ventas.models import PanelOrder


def line(name, kilos):
    """The line of a sale as the seed writes it. There is no catalogue here."""
    price = {"unit_price": "200.00", "discount": "0.00", "subtotal": "150.00"}
    sold = {"sale_mode": "weight", "quantity_kg": kilos, "pieces": None, "note": None}
    return {"product_id": 1, "product_name": name} | sold | price


def printed_key(name):
    out = StringIO()
    call_command("llave_de_ejemplo", name, stdout=out)
    return out.getvalue().strip()


class SampleAccountTests(TestCase):
    @override_settings(CARNI_PREVIEW=True)
    def test_the_key_of_a_sample_account_opens_its_own_things(self):
        sembrar_cuentas(line)
        sembrar_cuentas(line)  # the seed runs on every start: once is enough

        seen = {}
        for name in CUENTAS:
            client = APIClient()
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {printed_key(name)}")
            account = client.get("/api/v1/cuenta/").json()
            purchases = client.get("/api/v1/cuenta/compras/").json()
            seen[name] = (account["papel"], purchases["total"])

        self.assertEqual(
            seen,
            {
                "ana": (None, 1),
                "carla": (None, 1),
                "beto": ("carnicero", 1),
                "luis": ("repartidor", 1),
                "marta": ("carnicero", 1),
            },
        )

    @override_settings(CARNI_PREVIEW=True)
    def test_the_one_who_works_there_has_an_order_to_prepare(self):
        paid = PanelOrder(
            order_id=uuid.uuid4(),
            channel="online",
            status="confirmed",
            delivery_type="pickup",
            customer_name="Rosa Leija",
            lines=[line("New York Strip", "0.500")],
            total_mxn=Decimal("150.00"),
            created_at=timezone.now(),
        )
        models.Model.save(paid, force_insert=True)
        sembrar_cuentas(line)

        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {printed_key('beto')}")
        board = client.get("/api/v1/trabajo/tablero/").json()

        self.assertEqual([order["id"] for order in board["pedidos"]["taken"]], [str(paid.pk)])

    def test_outside_the_example_store_no_key_is_made(self):
        with self.assertRaisesMessage(CommandError, "tienda de ejemplo"):
            printed_key("ana")


def templates_of_the_example_store():
    templates = copy.deepcopy(settings.TEMPLATES)
    processors = templates[0]["OPTIONS"]["context_processors"]
    processors.append("cuentas.ejemplo.cuentas_de_ejemplo")
    return templates


@override_settings(ROOT_URLCONF="config.urls_preview", CARNI_PREVIEW=True)
class SampleEntryTests(TestCase):
    """`/acceso/` of the example store: there is no Supabase there, so one enters with a click."""

    ENTRY = "/acceso/ejemplo/"

    def setUp(self):
        sembrar_cuentas(line)

    def test_one_click_opens_the_session_of_that_account(self):
        response = self.client.post(self.ENTRY, {"cuenta": "beto"})

        self.assertRedirects(response, "/productos/", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/api/v1/cuenta/").json()["nombre"], "Beto Salas")

    def test_an_account_the_owner_blocked_stays_at_the_door(self):
        bloqueo.bloquear(CUENTAS["ana"].account_id, "Precio", "duena")

        response = self.client.post(self.ENTRY, {"cuenta": "ana"}, follow=True)

        self.assertRedirects(response, "/acceso/?suspendida=1")
        self.assertContains(response, bloqueo.SUSPENDED)
        self.assertEqual(self.client.get("/api/v1/cuenta/").status_code, 401)

    def test_the_page_offers_every_account_only_there(self):
        self.assertNotContains(self.client.get("/acceso/"), self.ENTRY)
        with override_settings(TEMPLATES=templates_of_the_example_store()):
            page = self.client.get("/acceso/")

        for account in CUENTAS:
            self.assertContains(page, f'name="cuenta" value="{account}"', count=1)

    def test_the_buttons_sit_on_a_light_surface_at_every_width(self):
        with override_settings(TEMPLATES=templates_of_the_example_store()):
            html = self.client.get("/acceso/").content.decode()
        css = (Path(settings.BASE_DIR).parent / "css" / "pages" / "acceso-page.css").read_text()

        block = re.search(r'<form class="([^"]*)"[^>]*action="/acceso/ejemplo/"', html)
        # `.acceso__cambio` is hidden on wide screens: the block has its own class.
        self.assertEqual(block.group(1).split(), ["acceso-ejemplo"])
        rule = re.search(r"\n\.acceso-ejemplo \{([^}]*)\}", css).group(1)
        self.assertIn("background: #fff;", rule)
        self.assertIn("color: #21130b;", rule)

    def test_nobody_enters_with_another_name_nor_outside_the_example_store(self):
        self.assertEqual(self.client.post(self.ENTRY, {"cuenta": "otra"}).status_code, 404)
        self.assertEqual(self.client.get(self.ENTRY).status_code, 405)
        with override_settings(CARNI_PREVIEW=False):
            self.assertEqual(self.client.post(self.ENTRY, {"cuenta": "ana"}).status_code, 404)
        with self.assertRaises(Resolver404):
            resolve(self.ENTRY, urlconf="config.urls")
