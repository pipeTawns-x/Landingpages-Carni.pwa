"""Every address of the API asked by every kind of person, and what each one gets.

The table is written out on purpose: a new address, or a new method of one that exists, fails here
until somebody decides who may use it. Carla is the person nobody else may see or touch, and
everything of hers carries her name, so one search in each answer finds a leak.
"""

import uuid

from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import URLResolver, get_resolver
from rest_framework.test import APIClient

from address.models import Address
from api.tests.test_cuenta import (
    browser,
    invite_session,
    make_account,
    online_purchase,
    open_session,
    with_key,
)
from asistente.models import Alerta, Mensaje
from billing_profile.models import BillingProfile
from cuentas import bloqueo, equipo
from cuentas.models import Trabajador
from inventory.models import Product
from panel.models import Profile
from panel.tests import insert_profile, sign_in_as_panel_admin
from ventas.models import PanelOrder
from ventas.tests.support import make_store

ANA = uuid.UUID("00000000-0000-4000-8000-00000000a001")
BETO = uuid.UUID("00000000-0000-4000-8000-00000000b001")
CARLA = uuid.UUID("00000000-0000-4000-8000-00000000c001")
LOLA = uuid.UUID("00000000-0000-4000-8000-00000000c002")
OWNER = uuid.UUID("00000000-0000-4000-8000-00000000d001")

API = "/api/v1/"
ADDRESSES = {
    "cuenta": "cuenta/",
    "compras": "cuenta/compras/",
    "compra": "cuenta/compras/{purchase}/",
    "resumen": "cuenta/resumen/",
    "direcciones": "cuenta/direcciones/",
    "direccion": "cuenta/direcciones/{address}/",
    "facturacion": "cuenta/facturacion/",
    "foto": "cuenta/foto/",
    "trabajo_pedidos": "trabajo/pedidos/",
    "trabajo_tablero": "trabajo/tablero/",
    "trabajo_mover": "trabajo/pedidos/{purchase}/mover/",
    "mensajes": "asistente/mensajes/",
    "alerta_revisada": "asistente/alertas/{alert}/revisada/",
    "acceso_negar": "asistente/alertas/{alert}/negar/",
    "acceso_devolver": "asistente/accesos/devolver/",
    "producto-list": "productos/",
    "producto-detail": "productos/{product}/",
    "api-root": "",
    "sesion": "cuenta/sesion/",
}

# The columns. `owner` is the administrator outside the panel, with her key or shopping in the
# store; `panel` is her session of the panel; `guest` is the one-day link that only looks.
WHO = ("visitor", "customer", "worker", "owner", "panel", "guest")
OWN = (401, 200, 200, 200, 200, 403)
OF_CARLA = (401, 404, 404, 404, 404, 403)
ANYONE = (200,) * 6
ONLY_THE_PANEL = (403, 403, 403, 403, 200, 403)
DOOR = "/panel/acceso/"
TO_THE_ASISTENTE = (DOOR, DOOR, DOOR, DOOR, "/panel/asistente/#riesgo", 403)

# (address, method) -> what each one gets: a status, or where it is sent.
TABLE = {
    ("cuenta", "get"): OWN,
    ("compras", "get"): OWN,
    ("compra", "get"): OF_CARLA,
    ("resumen", "get"): OWN,
    ("direcciones", "get"): OWN,
    ("direcciones", "post"): (401, 201, 201, 201, 201, 403),
    ("direccion", "get"): OF_CARLA,
    ("direccion", "put"): OF_CARLA,
    ("direccion", "patch"): OF_CARLA,
    ("direccion", "delete"): OF_CARLA,
    ("facturacion", "get"): OWN,
    ("facturacion", "put"): OF_CARLA,  # it asks for the address of Carla
    ("facturacion", "delete"): (401, 204, 204, 204, 204, 403),
    ("trabajo_pedidos", "get"): (401, 403, 200, 403, 403, 403),
    ("trabajo_tablero", "get"): (401, 403, 200, 403, 403, 403),
    # Another worker has that order: whoever works here is told so, and nobody else gets that far.
    ("trabajo_mover", "post"): (401, 403, 409, 403, 403, 403),
    ("foto", "get"): OF_CARLA,  # nobody here has one, and hers has no address of its own
    ("foto", "put"): (401, 400, 400, 400, 400, 403),
    ("foto", "delete"): (401, 204, 204, 204, 204, 403),
    ("mensajes", "get"): ANYONE,
    ("mensajes", "post"): ANYONE,
    ("mensajes", "delete"): (204,) * 6,
    ("alerta_revisada", "post"): TO_THE_ASISTENTE,
    ("acceso_negar", "post"): TO_THE_ASISTENTE,
    ("acceso_devolver", "post"): TO_THE_ASISTENTE,
    ("producto-list", "get"): ANYONE,
    ("producto-list", "post"): (403, 403, 403, 403, 201, 403),
    ("producto-detail", "get"): ANYONE,
    ("producto-detail", "put"): ONLY_THE_PANEL,
    ("producto-detail", "patch"): ONLY_THE_PANEL,
    ("producto-detail", "delete"): ONLY_THE_PANEL,
    ("api-root", "get"): (403, 200, 200, 200, 200, 200),
    # Last, because it closes the session of whoever asks.
    ("sesion", "post"): (401, 204, 204, 204, 204, 401),
    ("sesion", "delete"): (204,) * 6,
}
# These only listen to the session of the browser: a key alone is a visitor to them.
SESSION_ONLY = {
    "mensajes",
    "alerta_revisada",
    "acceso_negar",
    "acceso_devolver",
    "producto-list",
    "producto-detail",
    "api-root",
}
# And this one only to the key.
KEY_ONLY = {"sesion"}

METHODS = ("get", "post", "put", "patch", "delete")


def doors(patterns, prefix=""):
    """(name, view) of every address mounted under `api/v1/`."""
    for pattern in patterns:
        path = prefix + str(pattern.pattern)
        if isinstance(pattern, URLResolver):
            yield from doors(pattern.url_patterns, path)
        elif path.startswith(API.lstrip("/")):
            yield pattern.name, pattern.callback


def methods_of(view):
    """The methods a view of Django REST Framework answers; None for a plain Django view."""
    if getattr(view, "actions", None):
        return {method for method in METHODS if method in view.actions}
    if hasattr(view, "cls"):
        return {method for method in METHODS if hasattr(view.cls, method)}
    return None


def through_the_page(sign_in):
    """A browser where `sign_in` opened a session with the form of a page, now asking the API."""
    page = Client(enforce_csrf_checks=True)
    sign_in(page)
    client = browser()
    client.cookies = page.cookies
    return client


class PermissionTableTests(TestCase):
    def setUp(self):
        cache.clear()  # the limits per minute have their own tests
        self.addCleanup(cache.clear)
        make_account(ANA, "Ana Ruiz")
        make_account(BETO, "Beto Salas")
        make_account(CARLA, "Carla Gómez")
        insert_profile(OWNER, Profile.ADMIN)
        equipo.agregar(BETO, "Beto")
        store = make_store()
        self.category = store["meat"].pk

        carla = with_key(CARLA)
        home = carla.post(f"{API}cuenta/direcciones/", self.home("Privada Carla 22"), format="json")
        carla.put(f"{API}cuenta/facturacion/", {"direccion": home.json()["id"]}, format="json")
        # Her order is in the hands of another worker, not of Beto.
        purchase = online_purchase(CARLA, status="preparing", product="Corte de Carla")
        equipo.asignar(PanelOrder.objects.get(pk=purchase), equipo.agregar(LOLA, "Lola"))
        Mensaje.objects.create(cuenta=CARLA, rol=Mensaje.Rol.PERSONA, texto="soy Carla")
        self.ids = {
            "purchase": purchase,
            "address": home.json()["id"],
            "alert": Alerta.objects.create(tipo=Alerta.Tipo.values[0], cuenta=CARLA).pk,
            "product": store["bistec"].pk,
        }

    def home(self, street):
        return {"calle": street, "ciudad": "SLP", "estado": "SLP", "codigo_postal": "78000"}

    def product(self, name):
        return {
            "nombre": name,
            "categoria": self.category,
            "descripcion": "Marinada en casa.",
            "precio_lista": "189.50",
            "unidad": "kg",
            "cantidad_minima": "0.5",
            "existencia": "5",
            "activo": True,
        }

    def body(self, name, method):
        return {
            ("direcciones", "post"): self.home("Carranza 200"),
            ("direccion", "put"): self.home("Carranza 300"),
            ("direccion", "patch"): {"calle": "Carranza 400"},
            ("facturacion", "put"): {"direccion": self.ids["address"]},
            ("mensajes", "post"): {"mensaje": "hola"},
            ("trabajo_mover", "post"): {"a": "ready"},
            ("producto-list", "post"): self.product("Corte nuevo"),
            ("producto-detail", "put"): self.product("Corte cambiado"),
            ("producto-detail", "patch"): {"descripcion": "Otra descripción."},
        }.get((name, method))

    def call(self, client, name, method, *, csrf=True):
        token = client.cookies.get("csrftoken")
        headers = {"HTTP_X_CSRFTOKEN": token.value} if csrf and token else {}
        url = API + ADDRESSES[name].format(**self.ids)
        return getattr(client, method)(url, self.body(name, method), format="json", **headers)

    def not_theirs(self):
        """What only its owner may touch, and the catalogue and the alerts of the store."""
        return [
            list(rows.values())
            for rows in (
                Address.objects.filter(account_id=CARLA),
                BillingProfile.objects.filter(user__username=str(CARLA)),
                Mensaje.objects.filter(cuenta=CARLA),
                Alerta.objects.order_by("pk"),
                Product.objects.order_by("pk"),
            )
        ]

    def assert_table(self, client, kind, *, by_key=False):
        before = self.not_theirs()
        self.assertTrue(all(before))
        for (name, method), answers in TABLE.items():
            unheard = SESSION_ONLY if by_key else KEY_ONLY
            column = "visitor" if name in unheard else kind
            with self.subTest(address=name, method=method):
                response = self.call(client, name, method)

                got = response.status_code
                if got == 302:
                    got = response["Location"].partition("?")[0]
                self.assertEqual(got, answers[WHO.index(column)])
                self.assertNotIn("Carla", response.content.decode())
        if kind != "panel":
            self.assertEqual(self.not_theirs(), before)

    def signed_in(self, account):
        client = browser()
        self.assertEqual(open_session(client, account).status_code, 204)
        return client

    def test_the_table_covers_every_address_and_every_method(self):
        found = dict(doors(get_resolver().url_patterns))
        panel = through_the_page(sign_in_as_panel_admin)

        self.assertEqual(set(found), set(ADDRESSES))
        for name, view in found.items():
            asked = {method for address, method in TABLE if address == name}
            answered = methods_of(view)
            if answered is None:  # a plain view does not list them: it is asked one by one
                answered = {
                    method
                    for method in METHODS
                    if method in asked or self.call(panel, name, method).status_code != 405
                }
            with self.subTest(address=name):
                self.assertEqual(answered, asked)

    def test_a_visitor(self):
        self.assert_table(APIClient(), "visitor")

    def test_a_customer_with_the_key(self):
        self.assert_table(with_key(ANA), "customer", by_key=True)

    def test_a_customer_with_the_session(self):
        self.assert_table(self.signed_in(ANA), "customer")

    def test_a_worker_with_the_key(self):
        self.assert_table(with_key(BETO), "worker", by_key=True)

    def test_a_worker_with_the_session(self):
        self.assert_table(self.signed_in(BETO), "worker")

    def test_who_delivers_gets_what_any_worker_gets(self):
        equipo.poner_reparto(Trabajador.objects.get(account_id=BETO).pk, True)
        self.assert_table(self.signed_in(BETO), "worker")

    def test_who_left_the_team_is_a_customer_again(self):
        client = self.signed_in(BETO)
        equipo.quitar(Trabajador.objects.get(account_id=BETO).pk)
        self.assert_table(client, "customer")

    def test_a_blocked_account_opens_nothing_of_an_account(self):
        client = self.signed_in(ANA)
        bloqueo.bloquear(ANA, "Mensajes de riesgo", "duena")
        for (name, method), answers in TABLE.items():
            if answers in (OWN, OF_CARLA):
                with self.subTest(address=name, method=method):
                    self.assertEqual(self.call(client, name, method).status_code, 401)
                    self.assertEqual(self.call(with_key(ANA), name, method).status_code, 403)

    def test_the_administrator_with_the_key(self):
        self.assert_table(with_key(OWNER), "owner", by_key=True)

    def test_the_administrator_shopping_in_the_store(self):
        self.assert_table(self.signed_in(OWNER), "owner")

    def test_the_administrator_in_the_panel(self):
        self.assert_table(through_the_page(sign_in_as_panel_admin), "panel")

    def test_the_guest_of_the_one_day_link(self):
        self.assert_table(through_the_page(lambda page: invite_session(page, self)), "guest")

    def test_a_session_without_the_token_of_the_page_changes_nothing(self):
        customer = self.signed_in(ANA)
        panel = through_the_page(sign_in_as_panel_admin)
        before = self.not_theirs()

        for who, client in (("customer", customer), ("panel", panel)):
            for name, method in TABLE:
                if method == "get":
                    continue
                with self.subTest(who=who, address=name, method=method):
                    self.assertEqual(self.call(client, name, method, csrf=False).status_code, 403)

        self.assertEqual(self.not_theirs(), before)
        self.assertFalse(Address.objects.filter(account_id=ANA).exists())
