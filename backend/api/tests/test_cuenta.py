"""`/api/v1/cuenta/`: who is asking, and only what belongs to that account.

A person is known by the Django session of the browser or by the Supabase access token sent as
`Authorization: Bearer` (Postman and apps). The addresses are written out on purpose.
"""

import time
import uuid
from base64 import b64encode
from datetime import timedelta
from decimal import Decimal
from urllib.parse import urlencode

from django.conf import settings
from django.db import models
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from address.models import Address
from cuentas.models import LlavesCerradas, Trabajador
from panel.access import PANEL_INVITE_SESSION_KEY
from panel.test_invites import csrf_token_of, invite_url, issue
from panel.tests import OTHER_SECRET, insert_profile, make_token, sign_in_as_panel_admin
from panel.views import TOKEN_FIELD
from ventas.models import (
    AccountPhone,
    LoyaltyCustomer,
    LoyaltyTier,
    OrderAccount,
    PanelOrder,
    PhonePoints,
)
from ventas.tests.support import make_store

ACCOUNT_URL = "/api/v1/cuenta/"
SESSION_URL = "/api/v1/cuenta/sesion/"
PURCHASES_URL = "/api/v1/cuenta/compras/"

ANA = uuid.UUID("00000000-0000-4000-8000-00000000a001")
CARLA = uuid.UUID("00000000-0000-4000-8000-00000000c001")
BETO = uuid.UUID("00000000-0000-4000-8000-00000000b001")
CSRF = "c" * 32


def save_row(row):
    """Write a row of an unmanaged mirror, which refuses `save()` from Django."""
    models.Model.save(row, force_insert=True)
    return row


def make_account(account, name, points=0, masked="********00"):
    insert_profile(account, "customer")
    save_row(LoyaltyCustomer(user_id=account, full_name=name, points=points))
    save_row(AccountPhone(account_id=account, phone_masked=masked))


def make_order(
    days_ago=0,
    *,
    channel="web",
    status="delivered",
    total="250.00",
    product="Arrachera",
    kilos="1.5",
    phone="",
    delivery="pickup",
):
    order_id = uuid.uuid4()
    created = timezone.now() - timedelta(days=days_ago)
    save_row(
        PanelOrder(
            order_id=order_id,
            status=status,
            channel=channel,
            customer_phone=phone,
            delivery_type=delivery,
            currency="MXN",
            total_mxn=Decimal(total),
            created_at=created,
            lines=[{"product_name": product, "quantity_kg": kilos, "subtotal": total}],
        )
    )
    return order_id


def online_purchase(account, **order):
    order_id = make_order(**order)
    save_row(OrderAccount(order_id=order_id, account_id=account))
    return order_id


def counter_purchase(account, **order):
    order_id = make_order(channel="mostrador", **order)
    PhonePoints.objects.create(
        phone="4441234567",
        order_id=order_id,
        order_total=Decimal("100.00"),
        points=1,
        status=PhonePoints.Status.CREDITED,
        account_id=account,
        credited_at=timezone.now(),
    )
    return order_id


def key(account, **claims):
    claims.setdefault("email", "ana@example.test")
    return make_token(account, **claims)


def with_key(account, **claims):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {key(account, **claims)}")
    return client


def browser():
    """A client that is held to CSRF like a real browser, with its cookie already set."""
    client = APIClient(enforce_csrf_checks=True)
    client.cookies["csrftoken"] = CSRF
    return client


def open_session(client, account, **claims):
    return client.post(
        SESSION_URL,
        HTTP_AUTHORIZATION=f"Bearer {key(account, **claims)}",
        HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value,
    )


class KeyTests(TestCase):
    def setUp(self):
        make_account(ANA, "Ana Ruiz", points=40, masked="********67")

    def test_the_key_of_an_account_answers_what_is_its_own(self):
        response = with_key(ANA).get(ACCOUNT_URL)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "nombre": "Ana Ruiz",
                "correo": "ana@example.test",
                "telefono": "********67",
                "puntos": 40,
                "nivel": None,
                "lugar_del_nivel": None,
                "foto": None,
                "ubicacion": None,
                "papel": None,
                "trabaja_en_la_tienda": False,
            },
        )

    def test_a_key_that_is_not_good_answers_401_and_does_not_say_why(self):
        past = int(time.time()) - 7200
        head, payload, signature = key(ANA).split(".")
        altered = f"{head}.{payload}.{signature[::-1]}"
        for case, token in {
            "expired": key(ANA, iat=past, exp=past + 60),
            "another issuer": key(ANA, iss="http://other.test/auth/v1"),
            "another secret": make_token(ANA, key=OTHER_SECRET),
            "anonymous": key(ANA, is_anonymous=True),
            "the public key of the project": key(ANA, role="anon"),
            "altered": altered,
            "not a token": "abc",
        }.items():
            with self.subTest(case):
                response = APIClient().get(ACCOUNT_URL, HTTP_AUTHORIZATION=f"Bearer {token}")

                self.assertEqual(response.status_code, 401)
                self.assertEqual(response["WWW-Authenticate"], 'Bearer realm="api"')
                self.assertNotIn(b"Ana", response.content)
                self.assertNotIn(token.encode(), response.content)

    def test_an_hour_old_key_still_works_because_the_five_minutes_are_of_the_panel(self):
        old = int(time.time()) - 3600

        response = with_key(ANA, iat=old, exp=old + 7200).get(ACCOUNT_URL)

        self.assertEqual(response.status_code, 200)

    def test_without_an_account_every_address_of_the_account_is_closed(self):
        for url in (ACCOUNT_URL, PURCHASES_URL, f"{PURCHASES_URL}{uuid.uuid4()}/"):
            with self.subTest(url):
                self.assertEqual(APIClient().get(url).status_code, 401)

    def test_a_review_invite_has_no_account_to_show(self):
        client = Client()
        invite_session(client, self)

        response = client.get(ACCOUNT_URL)

        self.assertEqual(response.status_code, 403)
        self.assertNotIn(b"Ana", response.content)

    def test_the_key_of_the_administrator_does_not_write_products(self):
        admin = uuid.uuid4()
        insert_profile(admin, "admin")
        product = make_store()["bistec"]
        before = product.price_per_kg

        response = with_key(admin).patch(
            f"/api/v1/productos/{product.pk}/", {"precio_lista": "1.00"}, format="json"
        )

        self.assertEqual(response.status_code, 403)
        product.refresh_from_db()
        self.assertEqual(product.price_per_kg, before)


def invite_session(client, test):
    """Open the panel with a real review invite."""
    with override_settings(REVIEW_INVITES_ENABLED=True):
        admin = uuid.uuid4()
        insert_profile(admin, "admin")
        _invite, token = issue(supabase_user_id=admin)
        page = client.get(invite_url(token))
        client.post(invite_url(token), {"csrfmiddlewaretoken": csrf_token_of(page)})
    test.assertIn(PANEL_INVITE_SESSION_KEY, client.session)


class SessionTests(TestCase):
    def setUp(self):
        make_account(ANA, "Ana Ruiz")

    def test_a_new_password_closes_the_sessions_open_elsewhere(self):
        elsewhere, other_person, here = browser(), browser(), browser()
        make_account(CARLA, "Carla Díaz")
        open_session(elsewhere, ANA)
        open_session(other_person, CARLA)

        answer = here.post(
            SESSION_URL,
            {"cerrar_las_demas": True},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {key(ANA)}",
            HTTP_X_CSRFTOKEN=here.cookies["csrftoken"].value,
        )

        self.assertEqual(answer.status_code, 204)
        self.assertEqual(here.get(ACCOUNT_URL).status_code, 200)
        self.assertEqual(elsewhere.get(ACCOUNT_URL).status_code, 401)
        self.assertEqual(other_person.get(ACCOUNT_URL).status_code, 200)

    def test_a_new_password_refuses_the_keys_given_before_it(self):
        now = int(time.time())
        stolen, here = with_key(ANA, iat=now - 60), browser()
        of_carla = with_key(CARLA, iat=now - 60)
        make_account(CARLA, "Carla Díaz")
        self.assertEqual(stolen.get(ACCOUNT_URL).status_code, 200)

        here.post(
            SESSION_URL,
            {"cerrar_las_demas": True},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {key(ANA, iat=now)}",
            HTTP_X_CSRFTOKEN=here.cookies["csrftoken"].value,
        )

        self.assertEqual(stolen.get(ACCOUNT_URL).status_code, 401)
        self.assertEqual(open_session(browser(), ANA, iat=now - 60).status_code, 401)
        self.assertEqual(with_key(ANA, iat=now).get(ACCOUNT_URL).status_code, 200)
        self.assertEqual(of_carla.get(ACCOUNT_URL).status_code, 200)

    def test_a_key_given_before_the_new_password_does_not_open_the_panel_either(self):
        admin, now = uuid.uuid4(), int(time.time())
        insert_profile(admin, "admin")
        LlavesCerradas.objects.create(account_id=admin, valid_from=timezone.now())

        def hand_off(issued):
            origin = settings.PANEL_ALLOWED_ORIGINS[0]
            token = key(admin, iat=issued)
            address = reverse("panel:sesion")
            return Client().post(address, {TOKEN_FIELD: token}, headers={"Origin": origin})

        self.assertEqual(hand_off(now - 60).status_code, 403)
        self.assertEqual(hand_off(now + 1).status_code, 302)

    def test_a_new_password_keeps_what_this_browser_had_in_the_bag(self):
        here = browser()
        open_session(here, ANA)
        session = here.session
        session["bolsa"] = "lo que ya había elegido"
        session.save()

        here.post(
            SESSION_URL,
            {"cerrar_las_demas": True},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {key(ANA)}",
            HTTP_X_CSRFTOKEN=here.cookies["csrftoken"].value,
        )

        self.assertEqual(here.session.get("bolsa"), "lo que ya había elegido")
        self.assertEqual(here.get(ACCOUNT_URL).status_code, 200)

    def test_opening_the_store_somewhere_else_leaves_the_other_sessions_open(self):
        phone, computer = browser(), browser()

        open_session(phone, ANA)
        open_session(computer, ANA)

        self.assertEqual(phone.get(ACCOUNT_URL).status_code, 200)

    def test_the_key_opens_the_session_of_the_browser_and_delete_closes_it(self):
        client = browser()

        self.assertEqual(open_session(client, ANA).status_code, 204)
        self.assertEqual(client.get(ACCOUNT_URL).json()["nombre"], "Ana Ruiz")

        closed = client.delete(SESSION_URL, HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)
        self.assertEqual(closed.status_code, 204)
        self.assertEqual(client.get(ACCOUNT_URL).status_code, 401)

    def test_opening_and_closing_demand_the_csrf_token(self):
        client = browser()

        refused = client.post(SESSION_URL, HTTP_AUTHORIZATION=f"Bearer {key(ANA)}")
        self.assertEqual(refused.status_code, 403)
        self.assertEqual(client.get(ACCOUNT_URL).status_code, 401)

        open_session(client, ANA)
        self.assertEqual(client.delete(SESSION_URL).status_code, 403)
        self.assertEqual(client.get(ACCOUNT_URL).status_code, 200)

    def test_only_a_key_opens_a_session(self):
        client = browser()

        response = client.post(SESSION_URL, HTTP_X_CSRFTOKEN=CSRF)

        self.assertEqual(response.status_code, 401)
        self.assertNotIn("_auth_user_id", client.session)

    def test_a_session_opened_this_way_is_not_a_session_of_the_panel(self):
        admin = uuid.uuid4()
        insert_profile(admin, "admin")
        client = browser()

        open_session(client, admin)

        self.assertNotEqual(client.get("/panel/").status_code, 200)

    def test_who_is_working_in_the_panel_keeps_that_session(self):
        client = Client()
        admin = sign_in_as_panel_admin(client)
        client.cookies["csrftoken"] = CSRF

        self.assertEqual(open_session(client, admin).status_code, 204)

        self.assertEqual(client.get("/panel/").status_code, 200)


class PurchaseTests(TestCase):
    def setUp(self):
        make_account(ANA, "Ana Ruiz")
        make_account(CARLA, "Carla Soto")
        make_account(BETO, "Beto Luna")
        Trabajador.objects.create(account_id=BETO)
        self.online = online_purchase(ANA, days_ago=3, total="300.00")
        self.counter = counter_purchase(ANA, days_ago=1, total="90.00", product="Chorizo")
        self.of_carla = online_purchase(CARLA, days_ago=2, product="Ribeye")
        make_order(product="Guest order")

    def test_the_purchases_are_the_online_and_the_counter_ones_of_the_account_newest_first(self):
        data = with_key(ANA).get(PURCHASES_URL).json()

        self.assertEqual(data["total"], 2)
        self.assertEqual(
            [row["id"] for row in data["compras"]], [str(self.counter), str(self.online)]
        )
        first = data["compras"][0]
        self.assertEqual(first["folio"], str(self.counter)[:8])
        self.assertEqual(first["canal"], "mostrador")
        self.assertEqual(first["articulos"], "1.5 kg Chorizo")
        self.assertEqual(first["total"], "90.00")
        self.assertEqual(first["estado"], "Entregado")
        self.assertIn("fecha", first)

    def test_a_counter_sale_counts_when_it_is_paid_and_stays_after_a_return(self):
        client = browser()
        open_session(client, CARLA)
        before = client.get(PURCHASES_URL).json()["total"]
        waiting, returned = counter_purchase(CARLA), counter_purchase(CARLA)
        unpaid = PhonePoints.objects.get(order_id=waiting)
        unpaid.status, unpaid.credited_at = PhonePoints.Status.WAITING, None
        unpaid.save()
        cancelled = PhonePoints.objects.get(order_id=returned)
        cancelled.status = PhonePoints.Status.VOID
        cancelled.save()

        answer = client.get(PURCHASES_URL).json()

        self.assertEqual(answer["total"], before + 1)
        self.assertIn(str(returned), [bought["id"] for bought in answer["compras"]])

    def test_they_come_in_trays(self):
        client = with_key(ANA)

        first = client.get(PURCHASES_URL, {"cuantos": 1}).json()
        second = client.get(first["siguiente"]).json()

        self.assertEqual([row["id"] for row in first["compras"]], [str(self.counter)])
        self.assertEqual([row["id"] for row in second["compras"]], [str(self.online)])
        self.assertIsNone(second["siguiente"])

    def test_a_place_in_the_list_that_is_not_one_says_so_instead_of_failing(self):
        places = ("no-es-una-fecha", "", "2026-13-45", "0001-01-01T00:00:00+14:00", "\x00")
        for place in places:
            cursor = b64encode(urlencode({"p": place}).encode()).decode()
            with self.subTest(place=place):
                answer = with_key(ANA).get(PURCHASES_URL, {"despues": cursor})

                self.assertEqual(answer.status_code, 404)
                self.assertIn("ya no sirve", answer.json()["detail"])

    def test_what_is_not_yours_answers_404_like_what_does_not_exist(self):
        client = with_key(ANA)

        own = client.get(f"{PURCHASES_URL}{self.online}/")
        other = client.get(f"{PURCHASES_URL}{self.of_carla}/")
        missing = client.get(f"{PURCHASES_URL}{uuid.uuid4()}/")

        self.assertEqual(own.json()["total"], "300.00")
        self.assertEqual((other.status_code, missing.status_code), (404, 404))
        self.assertEqual(other.json(), missing.json())

    def test_who_works_in_the_store_sees_only_their_own_purchases(self):
        client = with_key(BETO)

        self.assertTrue(client.get(ACCOUNT_URL).json()["trabaja_en_la_tienda"])
        self.assertEqual(client.get(PURCHASES_URL).json()["compras"], [])
        self.assertEqual(client.get(f"{PURCHASES_URL}{self.online}/").status_code, 404)

    def test_the_address_cannot_ask_for_another_account(self):
        data = with_key(ANA).get(PURCHASES_URL, {"cuenta": str(CARLA)}).json()

        self.assertEqual(data["total"], 2)


class ProfileTests(TestCase):
    """What the header, the card of the menu and the window paint of a person."""

    def setUp(self):
        make_account(ANA, "Ana Ruiz")
        self.client = with_key(ANA)

    def _address(self, account, city):
        return Address.objects.create(
            account_id=account,
            street="Damián Carmona 100",
            city=city,
            state="SLP",
            country="México",
            postal_code="78000",
        )

    def test_the_zone_is_the_city_and_never_the_street(self):
        self._address(CARLA, "Matehuala")
        self.assertIsNone(self.client.get(ACCOUNT_URL).json()["ubicacion"])
        self._address(ANA, "San Luis Potosí")
        response = self.client.get(ACCOUNT_URL)
        self.assertEqual(response.json()["ubicacion"], "San Luis Potosí")
        self.assertNotContains(response, "Carmona")

    def test_the_address_on_the_invoices_goes_first(self):
        self._address(ANA, "San Luis Potosí")
        home = self._address(ANA, "Soledad de Graciano Sánchez")
        self.client.put("/api/v1/cuenta/facturacion/", {"direccion": home.pk})
        self.assertEqual(self.client.get(ACCOUNT_URL).json()["ubicacion"], home.city)

    def test_the_level_says_its_place_from_the_bottom(self):
        for pk, name, spend in ((1, "Bronce", "0"), (2, "Plata", "200"), (3, "Oro", "900")):
            save_row(LoyaltyTier(id=pk, name=name, min_spend_mxn=Decimal(spend), earn_pct=1))
        self.assertEqual(self.client.get(ACCOUNT_URL).json()["lugar_del_nivel"], 1)
        online_purchase(ANA, total="250.00")
        # Monday to Sunday: an order of right now is always of this week.
        answer = self.client.get(ACCOUNT_URL).json()
        self.assertEqual((answer["nivel"], answer["lugar_del_nivel"]), ("Plata", 2))

    def test_it_says_what_they_do_in_the_store_today(self):
        worker = Trabajador.objects.create(account_id=ANA)
        self.assertEqual(self.client.get(ACCOUNT_URL).json()["papel"], "carnicero")
        for change, role in (({"delivers": True}, "repartidor"), ({"is_active": False}, None)):
            Trabajador.objects.filter(pk=worker.pk).update(**change)
            self.assertEqual(self.client.get(ACCOUNT_URL).json()["papel"], role)

    def test_an_order_on_its_way_says_its_steps(self):
        cases = {
            ("preparing", "pickup"): (
                ["Pagado", "En preparación", "Listo para recoger", "Entregado"],
                1,
            ),
            ("out_for_delivery", "delivery"): (
                ["Pagado", "En preparación", "Listo para envío", "En camino", "Entregado"],
                3,
            ),
        }
        for (status, delivery), (steps, at) in cases.items():
            with self.subTest(status=status):
                order_id = online_purchase(ANA, status=status, delivery=delivery)
                bought = self.client.get(f"{PURCHASES_URL}{order_id}/").json()
                self.assertEqual(bought["avance"], {"pasos": steps, "va_en": at})
                self.assertFalse(bought["cancelada"])

    def test_an_order_that_ended_has_no_steps(self):
        for status, cancelled in (("delivered", False), ("cancelled", True), ("pending", False)):
            with self.subTest(status=status):
                order_id = online_purchase(ANA, status=status)
                bought = self.client.get(f"{PURCHASES_URL}{order_id}/").json()
                self.assertIsNone(bought["avance"])
                self.assertEqual(bought["cancelada"], cancelled)
