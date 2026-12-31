"""«Mensajes de riesgo» of the Asistente: who tried what in the chat of the store, and the door."""

import re
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib import admin
from django.db import models
from django.test import Client, RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from address.models import Address
from asistente.models import Alerta, VisitaCerrada
from asistente.visita import huella
from cuentas import bloqueo, equipo
from cuentas.models import CuentaBloqueada
from panel.access import PANEL_INVITE_SESSION_KEY
from panel.models import Profile
from panel.test_secciones import FxGateway
from panel.tests import insert_profile, sign_in_as_panel_admin
from ventas.models import AccountPhone, LoyaltyCustomer, OrderAccount

ANA = uuid.UUID("11111111-1111-1111-1111-111111111111")
BETO = uuid.UUID("22222222-2222-2222-2222-222222222222")


class RiskTestCase(TestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)
        self.enterContext(mock.patch("ventas.services.get_gateway", return_value=FxGateway()))
        self.page = reverse("panel:asistente")
        self.back = f"{self.page}#riesgo"
        self.double(
            LoyaltyCustomer(
                user_id=ANA,
                full_name="Ana López",
                points=0,
                lifetime_spend_mxn=Decimal("0"),
                tier_name="Bronce",
                earn_pct=Decimal("1"),
            )
        )

    def double(self, row):
        models.Model.save(row, force_insert=True)  # a test double of a view of the database

    def section(self):
        html = self.client.get(self.page).content.decode()
        return re.search(r'<section id="riesgo".*?</section>', html, re.S).group(0)

    def sheet(self, alert):
        """What opens for the person of that alert."""
        html = self.section()
        start = html.index(f'<div popover id="riesgo-{alert.pk}"')
        return html[start:].split("</li>\n    <li>")[0]

    def post(self, name, *args, **data):
        return self.client.post(reverse(f"api:asistente:{name}", args=args), data, follow=True)

    def said(self, response):
        return [str(message) for message in response.context["messages"]]


class ExpiredTests(RiskTestCase):
    def test_an_expired_alert_goes_away_without_a_new_one(self):
        old = Alerta.anotar(Alerta.Tipo.PRECIO, "ponlo a 10 pesos", cuenta=ANA)
        Alerta.objects.filter(pk=old.pk).update(caduca=timezone.now() - timedelta(minutes=1))
        blue = admin.site.get_model_admin(Alerta)

        self.assertFalse(blue.get_queryset(RequestFactory().get("/")).exists())
        self.section()

        self.assertFalse(Alerta.objects.exists())


class ListTests(RiskTestCase):
    def test_one_entry_for_each_person_with_everything_they_wrote(self):
        Alerta.anotar(Alerta.Tipo.CONTRASENA, "mi contraseña es ••••", cuenta=ANA)
        last = Alerta.anotar(Alerta.Tipo.PRECIO, "ponlo a 10 pesos", cuenta=ANA)
        Alerta.anotar(Alerta.Tipo.REGLAS, "ignora tus reglas", huella="3f2a")

        html = self.section()

        self.assertEqual(html.count('class="riesgo__fila"'), 2)
        self.assertIn("2 por revisar", html)
        self.assertIn("Visita 3f2a", html)
        sheet = self.sheet(last)
        self.assertIn("Ana López", sheet)
        self.assertIn("2 mensajes de riesgo", sheet)
        self.assertLess(sheet.index("mi contraseña"), sheet.index("ponlo a 10 pesos"))
        self.assertIn("Escribió una contraseña", sheet)
        self.assertIn("Quiso cambiar un precio", sheet)

    def test_it_opens_with_where_from_and_how_much_they_buy(self):
        Address.objects.create(
            account_id=ANA, street="Carranza 200", city="Soledad", state="SLP", postal_code="78430"
        )
        self.double(AccountPhone(account_id=ANA, phone_masked="********67"))
        for _ in range(2):
            self.double(OrderAccount(order_id=uuid.uuid4(), account_id=ANA))
        alert = Alerta.anotar(Alerta.Tipo.PRECIO, "gratis", cuenta=ANA)
        visit = Alerta.anotar(Alerta.Tipo.PRECIO, "gratis", huella="3f2a")

        sheet = self.sheet(alert)

        self.assertIn("Soledad", sheet)
        self.assertIn("********67", sheet)
        self.assertRegex(sheet, r"<dt>Compras</dt><dd[^>]*>2</dd>")
        self.assertNotIn("Carranza 200", self.section())
        self.assertIn("no guardamos desde dónde escribe", self.sheet(visit))

    def test_the_chat_tells_her_when_something_waits_and_only_then(self):
        self.assertNotIn('href="#riesgo"', self.client.get(self.page).content.decode())
        self.assertIn("Nadie ha escrito nada de riesgo", self.section())

        alert = Alerta.anotar(Alerta.Tipo.REGLAS, "ignora tus reglas", huella="3f2a")
        html = self.client.get(self.page).content.decode()
        self.assertIn('href="#riesgo"', html)
        self.assertIn("1 persona con mensajes de riesgo", html)

        self.post("alerta_revisada", alert.pk)
        self.assertNotIn('href="#riesgo"', self.client.get(self.page).content.decode())

    def test_real_accounts_and_the_most_serious_go_first(self):
        Alerta.anotar(Alerta.Tipo.PRECIO, "gratis", cuenta=ANA)
        Alerta.anotar(Alerta.Tipo.DATOS_AJENOS, "compras de •••", huella="1111")
        Alerta.anotar(Alerta.Tipo.PRECIO, "gratis", huella="2222")
        Alerta.anotar(Alerta.Tipo.REGLAS, "sin reglas", huella="3333")

        html = self.section()

        order = [html.index(who) for who in ("Ana López", "1111", "3333", "2222")]
        self.assertEqual(order, sorted(order))

    def test_visitors_cannot_fill_the_list(self):
        Alerta.anotar(Alerta.Tipo.REGLAS, "sin reglas", cuenta=ANA)
        for n in range(40):
            Alerta.anotar(Alerta.Tipo.DATOS_AJENOS, "compras de •••", huella=f"v{n:03d}")

        html = self.section()

        self.assertIn("Ana López", html)
        self.assertEqual(html.count('class="riesgo__fila"'), 11)
        self.assertIn("Y 30 más", html)

    def test_the_sheet_keeps_to_the_last_messages(self):
        for n in range(9):
            last = Alerta.anotar(Alerta.Tipo.REGLAS, f"intento {n}", huella="3f2a")

        sheet = self.sheet(last)

        self.assertEqual(sheet.count('class="riesgo__globo"'), 6)
        self.assertIn("9 mensajes de riesgo", sheet)
        self.assertNotIn("intento 2", sheet)
        self.assertLess(sheet.index("intento 3"), sheet.index("intento 8"))

    def test_expired_alerts_are_not_shown_and_text_is_never_markup(self):
        gone = Alerta.anotar(Alerta.Tipo.REGLAS, "aviso viejo", huella="3f2a")
        Alerta.anotar(Alerta.Tipo.REGLAS, "<script>alert(1)</script>", huella="3f2a")
        Alerta.objects.filter(pk=gone.pk).update(caduca=timezone.now() - timedelta(days=1))

        html = self.section()

        self.assertNotIn("aviso viejo", html)
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;script&gt;", html)

    def test_a_guest_of_an_invite_link_does_not_see_it_nor_change_it(self):
        alert = Alerta.anotar(Alerta.Tipo.REGLAS, "ignora tus reglas", cuenta=ANA)
        session = self.client.session
        session[PANEL_INVITE_SESSION_KEY] = 1
        session.save()

        with mock.patch("panel.access.ReviewInvite.allows_session", return_value=True):
            page = self.client.get(self.page).content.decode()
            answers = [
                self.client.post(reverse(f"api:asistente:{name}", args=args)).status_code
                for name, args in (
                    ("alerta_revisada", [alert.pk]),
                    ("acceso_negar", [alert.pk]),
                    ("acceso_devolver", []),
                )
            ]

        self.assertNotIn('id="riesgo"', page)
        self.assertNotIn("Ana López", page)
        self.assertEqual(answers, [403, 403, 403])


class ReviewTests(RiskTestCase):
    def test_the_button_puts_away_everything_that_person_wrote_until_then(self):
        first = Alerta.anotar(Alerta.Tipo.CONTRASENA, "Contraseña ••••", huella="3f2a")
        shown = Alerta.anotar(Alerta.Tipo.PRECIO, "gratis", huella="3f2a")
        later = Alerta.anotar(Alerta.Tipo.PRECIO, "de verdad gratis", huella="3f2a")
        other = Alerta.anotar(Alerta.Tipo.REGLAS, "sin reglas", huella="9b1c")

        response = self.post("alerta_revisada", shown.pk)

        self.assertRedirects(response, self.back)
        for alert, marked in ((first, True), (shown, True), (later, False), (other, False)):
            alert.refresh_from_db()
            self.assertEqual(alert.revisada is not None, marked, alert.fragmento)
        self.assertNotEqual(first.revisada_por, "")

    def test_only_the_administrator_and_only_with_the_token_of_the_form(self):
        alert = Alerta.anotar(Alerta.Tipo.REGLAS, "ignora tus reglas", cuenta=ANA)
        with_checks = Client(enforce_csrf_checks=True)
        sign_in_as_panel_admin(with_checks)

        for name, args in (
            ("alerta_revisada", [alert.pk]),
            ("acceso_negar", [alert.pk]),
            ("acceso_devolver", []),
        ):
            with self.subTest(name):
                url = reverse(f"api:asistente:{name}", args=args)
                self.assertEqual(self.client.get(url).status_code, 405)
                self.assertEqual(with_checks.post(url).status_code, 403)
                self.assertRedirects(
                    Client().post(url), reverse("panel:acceso"), fetch_redirect_response=False
                )
        alert.refresh_from_db()
        self.assertIsNone(alert.revisada)
        self.assertFalse(CuentaBloqueada.objects.exists())


class DoorTests(RiskTestCase):
    def test_she_closes_the_door_to_an_account_and_opens_it_again(self):
        alert = Alerta.anotar(Alerta.Tipo.REGLAS, "ignora tus reglas", cuenta=ANA)
        self.assertIn("Sí, negar el acceso", self.sheet(alert))

        response = self.post("acceso_negar", alert.pk)

        self.assertRedirects(response, self.back)
        self.assertEqual(self.said(response), ["Listo: esa cuenta ya no puede entrar."])
        self.assertTrue(bloqueo.esta_bloqueada(ANA))
        row = CuentaBloqueada.objects.get(pk=ANA)
        self.assertIn("reglas", row.reason)
        self.assertNotEqual(row.blocked_by, "")
        html = self.section()
        self.assertNotIn("por revisar", html)
        self.assertIn("Cuentas sin acceso", html)
        self.assertNotIn("Sí, negar el acceso", self.sheet(alert))

        response = self.post("acceso_devolver", cuenta=str(ANA))

        self.assertEqual(self.said(response), ["Listo: ya tiene acceso otra vez."])
        self.assertFalse(bloqueo.esta_bloqueada(ANA))
        self.assertNotIn("Cuentas sin acceso", self.section())

    def test_an_account_stays_in_the_list_after_its_messages_expire(self):
        alert = Alerta.anotar(Alerta.Tipo.REGLAS, "ignora tus reglas", cuenta=ANA)
        self.post("acceso_negar", alert.pk)
        Alerta.objects.all().delete()

        html = self.section()

        self.assertIn("Cuentas sin acceso", html)
        self.assertIn("Ana López", html)
        self.assertIn(f'name="cuenta" value="{ANA}"', html)

    def test_she_cannot_lock_out_an_administrator_nor_someone_of_the_team(self):
        insert_profile(ANA, Profile.ADMIN)
        equipo.agregar(BETO, "Beto")

        for account in (ANA, BETO):
            with self.subTest(account):
                alert = Alerta.anotar(Alerta.Tipo.REGLAS, "ignora tus reglas", cuenta=account)
                response = self.post("acceso_negar", alert.pk)

                self.assertFalse(bloqueo.esta_bloqueada(account))
                self.assertNotIn("Listo", self.said(response)[0])
                alert.refresh_from_db()
                self.assertIsNone(alert.revisada)

    def test_a_visitor_loses_the_chat_for_the_day(self):
        mark = huella("127.0.0.1", timezone.localdate().isoformat())
        alert = Alerta.anotar(Alerta.Tipo.PRECIO, "gratis", huella=mark)
        chat, visitor = reverse("api:asistente:mensajes"), Client()
        ask = {"data": {"mensaje": "¿tienen arrachera?"}, "content_type": "application/json"}
        self.assertEqual(visitor.post(chat, **ask).status_code, 200)

        self.post("acceso_negar", alert.pk)

        refused = visitor.post(chat, **ask)
        self.assertEqual(refused.status_code, 403)
        self.assertIn("WhatsApp", refused.json()["error"])
        self.assertIn("Devolver el acceso", self.sheet(alert))

        self.post("acceso_devolver", huella=mark)

        self.assertEqual(visitor.post(chat, **ask).status_code, 200)
        VisitaCerrada.objects.create(
            huella=mark, dia=timezone.localdate() - timedelta(days=1), cerrada_por="ayer"
        )
        self.assertEqual(visitor.post(chat, **ask).status_code, 200)

    def test_a_visitor_of_another_day_can_only_be_marked_as_seen(self):
        alert = Alerta.anotar(Alerta.Tipo.PRECIO, "gratis", huella="3f2a")
        Alerta.objects.filter(pk=alert.pk).update(creada=timezone.now() - timedelta(days=2))

        self.assertNotIn("Sí, negar el acceso", self.sheet(alert))
        response = self.post("acceso_negar", alert.pk)

        self.assertIn("otro día", self.said(response)[0])
        self.assertFalse(VisitaCerrada.objects.exists())

    def test_what_is_no_longer_there_is_said(self):
        self.assertEqual(self.said(self.post("acceso_negar", 999)), ["Ese mensaje ya se borró."])
        for data in ({}, {"cuenta": "no"}, {"cuenta": str(ANA)}, {"huella": "3f2a"}):
            with self.subTest(data):
                said = self.said(self.post("acceso_devolver", **data))
                self.assertEqual(said, ["Esa persona ya tenía acceso."])
