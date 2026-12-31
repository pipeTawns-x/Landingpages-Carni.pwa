"""Trabajadores: who works in the store and who delivers today.

Someone is added by phone and taken off without deleting their row.
"""

import re
import uuid
from datetime import timedelta
from unittest import mock

from django.contrib.messages import get_messages
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from api.tests.test_cuenta import invite_session, make_order
from cuentas import bloqueo, equipo, turnos
from cuentas.models import Trabajador
from panel.test_secciones import FxGateway
from panel.tests import sign_in_as_panel_admin
from ventas.models import OrderAssignment
from ventas.puntos_telefono import AccountMatch

BETO = uuid.UUID("00000000-0000-4000-8000-00000000b001")
FOUND = AccountMatch(BETO, "B*** S***")
PHONE = "444 123 45 67"


class TeamTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        sign_in_as_panel_admin(self.client)
        self.enterContext(mock.patch("ventas.services.get_gateway", return_value=FxGateway()))
        self.lookup = self.enterContext(
            mock.patch("cuentas.equipo.find_verified_account_by_phone", return_value=FOUND)
        )
        self.section = reverse("panel:trabajadores")

    def send(self, **data):
        return self.client.post(reverse("panel:equipo"), data)

    def page(self):
        html = self.client.get(self.section).content.decode()
        return re.search(r'<section id="colaboradores".*?<section aria', html, re.S).group(0)

    def said(self, response):
        return [str(message) for message in get_messages(response.wsgi_request)]

    def add(self, name="Beto"):
        self.send(accion="buscar", phone=PHONE)
        return self.send(accion="agregar", name=name)


class SearchAndAddTests(TeamTestCase):
    def test_a_phone_shows_the_masked_account_before_adding_it(self):
        response = self.send(accion="buscar", phone="+52 444 123 4567")

        self.assertRedirects(response, self.section, fetch_redirect_response=False)
        self.lookup.assert_called_once_with("4441234567")
        self.assertIn("B*** S***", self.page())
        self.assertFalse(Trabajador.objects.exists())

    def test_confirming_adds_the_account_with_the_name_the_store_gives_them(self):
        response = self.add()

        worker = Trabajador.objects.get()
        self.assertEqual((worker.account_id, worker.name, worker.is_active), (BETO, "Beto", True))
        self.assertEqual(self.said(response)[-1], "Listo: Beto ya está en el equipo.")
        self.assertIn(">Beto</span>", self.page())
        self.assertNotIn("B*** S***", self.page())

    def test_the_old_address_in_ajustes_leads_here(self):
        response = self.client.get(f"{reverse('panel:ajustes')}?seccion=equipo")

        self.assertRedirects(response, self.section)
        self.assertNotIn(
            'data-aj-valor="equipo"', self.client.get("/panel/ajustes/").content.decode()
        )

    def test_a_phone_with_no_account_says_so(self):
        self.lookup.return_value = None

        response = self.send(accion="buscar", phone=PHONE)

        self.assertEqual(
            self.said(response),
            [
                "No hay una cuenta con ese teléfono comprobado. Pídele que se registre en la "
                "tienda y escriba el código que le llega por SMS."
            ],
        )
        self.assertNotIn('value="agregar"', self.page())

    def test_without_text_messages_it_says_what_is_missing_to_add_someone(self):
        missing = "Falta conectar los SMS"

        with override_settings(SMS_CODES=False):
            self.assertContains(self.client.get(self.section), missing)
        with override_settings(SMS_CODES=True):
            self.assertNotContains(self.client.get(self.section), missing)

    def test_a_suspended_account_is_not_offered(self):
        bloqueo.bloquear(BETO, "Mensajes de riesgo", "duena")

        said = self.said(self.send(accion="buscar", phone=PHONE))[-1]

        self.assertIn("no tiene acceso", said)
        self.send(accion="agregar", name="Beto")
        self.assertEqual(equipo.activos().count(), 0)

    def test_an_account_suspended_after_the_search_is_not_added(self):
        self.send(accion="buscar", phone=PHONE)
        bloqueo.bloquear(BETO, "Mensajes de riesgo", "duena")

        said = self.said(self.send(accion="agregar", name="Beto"))[-1]

        self.assertIn("no tiene acceso", said)
        self.assertFalse(Trabajador.objects.exists())

    def test_a_short_phone_is_not_looked_up(self):
        response = self.send(accion="buscar", phone="444")

        self.assertEqual(self.said(response), ["Escribe los 10 dígitos del número."])
        self.lookup.assert_not_called()

    def test_nobody_is_added_without_searching_first(self):
        response = self.send(accion="agregar", name="Alguien", account_id=str(BETO))

        self.assertEqual(self.said(response), ["Busca el teléfono otra vez."])
        self.assertFalse(Trabajador.objects.exists())

    def test_the_name_is_asked_for(self):
        self.send(accion="buscar", phone=PHONE)

        response = self.send(accion="agregar", name="  ")

        self.assertEqual(self.said(response)[-1], "Escribe cómo le dices.")
        self.assertFalse(Trabajador.objects.exists())
        self.assertIn('value="agregar"', self.page(), "the account found is still there to add")


class RemoveTests(TeamTestCase):
    def setUp(self):
        super().setUp()
        self.add()
        self.worker = Trabajador.objects.get()

    def test_taking_someone_off_keeps_their_row(self):
        response = self.send(accion="quitar", id=self.worker.pk)

        self.worker.refresh_from_db()
        self.assertFalse(self.worker.is_active)
        self.assertEqual(self.said(response)[-1], "Listo: Beto ya no está en el equipo.")
        self.assertNotIn(">Beto</span>", self.page())
        self.assertEqual(equipo.activos().count(), 0)

    def test_it_says_what_they_left_half_done_and_where_to_give_it(self):
        order = make_order(status="preparing")
        OrderAssignment.objects.create(order_id=order, staff_ref=str(BETO), staff_name="Beto")

        said = self.said(self.send(accion="quitar", id=self.worker.pk))[-1]

        self.assertEqual(
            said,
            "Listo: Beto ya no está en el equipo. Dejó un pedido en preparación: dáselo a otra "
            "persona desde Pedidos.",
        )

    def test_adding_them_again_brings_the_same_row_back(self):
        self.send(accion="quitar", id=self.worker.pk)
        self.add(name="Beto S.")

        worker = Trabajador.objects.get()
        self.assertEqual(
            (worker.pk, worker.name, worker.is_active), (self.worker.pk, "Beto S.", True)
        )

    def test_a_row_that_is_not_there_changes_nothing(self):
        response = self.send(accion="quitar", id="999999")

        self.assertEqual(response.status_code, 302)
        self.worker.refresh_from_db()
        self.assertTrue(self.worker.is_active)


class SwitchTests(TeamTestCase):
    def setUp(self):
        super().setUp()
        self.add()
        self.worker = Trabajador.objects.get()

    def turn(self, on):
        return self.said(self.send(accion="reparto", id=self.worker.pk, activo="1" if on else "0"))

    def test_it_says_who_delivers_today_until_it_is_turned_again(self):
        self.assertIn('aria-checked="false"', self.page())
        self.assertIn("Todos preparan", self.page())

        self.assertEqual(self.turn(True)[-1], "Listo: Beto reparte desde ahora.")

        self.worker.refresh_from_db()
        self.assertTrue(self.worker.delivers)
        self.assertIsNotNone(self.worker.delivers_since)
        self.assertIn('aria-checked="true"', self.page())
        self.assertIn("Hoy reparte Beto", self.page())
        self.assertEqual(self.turn(False)[-1], "Listo: Beto vuelve a preparar pedidos.")
        self.worker.refresh_from_db()
        self.assertFalse(self.worker.delivers)

    def test_it_warns_about_what_they_have_half_done(self):
        order = make_order(status="preparing")
        OrderAssignment.objects.create(order_id=order, staff_ref=str(BETO), staff_name="Beto")

        said = self.turn(True)[-1]

        self.assertIn("Beto reparte desde ahora. Todavía prepara un pedido; lo termina", said)

    def test_someone_who_left_the_team_has_no_switch(self):
        self.send(accion="quitar", id=self.worker.pk)

        self.assertEqual(self.turn(True)[-1], "Esa persona ya no está en el equipo.")
        self.worker.refresh_from_db()
        self.assertFalse(self.worker.delivers)


class HowOrdersArriveTests(TeamTestCase):
    def test_the_owner_chooses_between_the_two_ways(self):
        self.assertTrue(turnos.automatico())
        self.assertIn('value="1" aria-pressed="true"', self.page())

        said = self.said(self.send(accion="modo", automatico="0"))

        self.assertEqual(
            said[-1], "Listo: cada quien toma sus pedidos, y el más rápido se lo queda."
        )
        self.assertFalse(turnos.automatico())
        self.assertIn('value="0" aria-pressed="true"', self.page())
        self.send(accion="modo", automatico="1")
        self.assertTrue(turnos.automatico())

    def test_each_person_shows_if_they_are_here_and_what_they_prepared(self):
        self.add()
        self.assertNotIn("Conectado", self.page())
        turnos.anotar_llegada(Trabajador.objects.get())
        for kilos in ("2.500", "1.000"):
            OrderAssignment.objects.create(
                order_id=uuid.uuid4(),
                staff_ref=str(BETO),
                staff_name="Beto",
                lines_count=2,
                kilos=kilos,
                started_at=timezone.now() - timedelta(minutes=5),
                finished_at=timezone.now(),
            )

        page = self.page()

        self.assertIn("Conectado", page)
        self.assertIn("2 pedidos · 3.5 kg · 4 productos", page)


class WhoMayChangeTheTeamTests(TeamTestCase):
    def test_without_the_panel_open_nothing_happens(self):
        self.client.logout()

        response = self.send(accion="buscar", phone=PHONE)

        self.assertRedirects(response, reverse("panel:acceso"), fetch_redirect_response=False)
        self.lookup.assert_not_called()

    def test_a_review_invite_cannot_search_nor_add(self):
        self.client.logout()
        invite_session(self.client, self)

        for data in (
            {"accion": "buscar", "phone": PHONE},
            {"accion": "agregar", "name": "X"},
            {"accion": "modo", "automatico": "0"},
        ):
            self.assertEqual(self.send(**data).status_code, 403, data)

        self.lookup.assert_not_called()
        self.assertFalse(Trabajador.objects.exists())
        self.assertTrue(turnos.automatico())

    def test_it_only_takes_a_post(self):
        self.assertEqual(self.client.get(reverse("panel:equipo")).status_code, 405)

    def test_an_action_nobody_knows_is_a_bad_request(self):
        self.assertEqual(self.send(accion="borrar_todo").status_code, 400)


class ExampleStoreLookupTests(TestCase):
    """The example store has no Postgres door: its sample accounts are found by their phone."""

    @override_settings(ACCOUNT_BY_PHONE="cuentas.ejemplo.por_telefono")
    def test_a_sample_phone_finds_its_account(self):
        found = equipo.buscar("4440000001")

        self.assertEqual(str(found.id), "00000000-0000-4000-8000-000000000001")
        self.assertEqual(found.masked_name, "A*** M***")

    @override_settings(
        ACCOUNT_BY_PHONE="cuentas.ejemplo.por_telefono", CARNI_LOGIN_SERVICE="http://login.test"
    )
    def test_who_signed_up_in_this_computer_is_found_by_the_phone_they_proved(self):
        with mock.patch(
            "config.login_de_ejemplo.cuenta_verificada", return_value=(BETO, "Felipe Mora")
        ) as asked:
            found = equipo.buscar("4441234567")

        asked.assert_called_once_with("4441234567")
        self.assertEqual((found.id, found.masked_name), (BETO, "F*** M***"))

    def test_outside_the_example_store_the_sample_phone_finds_nobody(self):
        self.assertIsNone(equipo.buscar("4440000001"))


class WhoPreparesTests(TeamTestCase):
    def setUp(self):
        super().setUp()
        self.beto = equipo.agregar(BETO, "Beto")
        self.lola = equipo.agregar(uuid.uuid4(), "Lola")
        self.gone = equipo.agregar(uuid.uuid4(), "Memo")
        equipo.quitar(self.gone.pk)
        self.order = make_order(status="confirmed", kilos="2.500")

    def assign(self, worker, order=None, **data):
        url = reverse("panel:asignar", args=[order or self.order])
        return self.client.post(url, {"trabajador": worker.pk, **data})

    def detail(self):
        url = reverse("ventas:pedido_detalle", args=[self.order])
        return self.client.get(url).content.decode()

    def options(self, html):
        select = re.search(r"<select[^>]*name=\"trabajador\".*?</select>", html, re.S).group(0)
        return re.findall(r"<option[^>]*>([^<]+)</option>", select)

    def test_the_ticket_on_the_board_and_the_page_of_the_order_offer_the_team(self):
        board = self.client.get(reverse("orders:board")).content.decode()

        for html in (board, self.detail()):
            self.assertEqual(self.options(html), ["Elige…", "Beto", "Lola"])
        self.assertIn(reverse("panel:asignar", args=[self.order]), board)

    def test_choosing_someone_saves_it_on_the_assignment_of_the_order(self):
        response = self.assign(self.beto)

        row = OrderAssignment.objects.get()
        self.assertEqual(
            (row.order_id, row.staff_ref, row.staff_name), (self.order, str(BETO), "Beto")
        )
        self.assertEqual((row.lines_count, str(row.kilos)), (1, "2.500"))
        self.assertRedirects(response, reverse("orders:board"), fetch_redirect_response=False)
        self.assertEqual(self.said(response)[-1], "Listo: ese pedido lo prepara Beto.")
        self.assertRegex(self.detail(), rf'<option value="{self.beto.pk}" selected>Beto<')

    def test_choosing_again_changes_the_person_and_keeps_one_row(self):
        self.assign(self.beto)
        self.assign(self.lola)

        row = OrderAssignment.objects.get()
        self.assertEqual(row.staff_name, "Lola")

    def test_it_goes_back_to_the_page_it_came_from_and_nowhere_else(self):
        page = reverse("ventas:pedido_detalle", args=[self.order])

        self.assertRedirects(self.assign(self.beto, next=page), page, fetch_redirect_response=False)
        self.assertRedirects(
            self.assign(self.lola, next="https://otro.example/"),
            reverse("orders:board"),
            fetch_redirect_response=False,
        )

    def test_the_move_to_preparing_keeps_who_was_chosen_and_counts_from_then(self):
        self.assign(self.beto)
        OrderAssignment.objects.update(started_at=timezone.now() - timedelta(hours=3))

        self.client.post(reverse("orders:mover", args=[self.order]), {"status": "preparing"})

        row = OrderAssignment.objects.get()
        self.assertEqual(row.staff_name, "Beto")
        self.assertLess(timezone.now() - row.started_at, timedelta(minutes=1))

    def test_someone_taken_off_the_team_cannot_be_chosen(self):
        response = self.assign(self.gone)

        self.assertFalse(OrderAssignment.objects.exists())
        self.assertEqual(self.said(response)[-1], "Elige a alguien del equipo.")

    def test_a_number_that_is_not_a_plain_one_is_nobody(self):
        # «²».isdigit() is true and int("²") breaks: the page has to answer, not fall.
        url = reverse("panel:asignar", args=[self.order])
        response = self.client.post(url, {"trabajador": "²"})

        self.assertEqual(self.said(response)[-1], "Elige a alguien del equipo.")
        response = self.send(accion="reparto", id="²", activo="1")
        self.assertEqual(self.said(response)[-1], "Esa persona ya no está en el equipo.")

    def test_an_order_already_prepared_keeps_who_prepared_it(self):
        ready = make_order(status="ready")

        response = self.assign(self.beto, order=ready)

        self.assertFalse(OrderAssignment.objects.exists())
        self.assertEqual(self.said(response)[-1], "Ese pedido ya no está en preparación.")

    def test_a_review_invite_cannot_choose(self):
        self.client.logout()
        invite_session(self.client, self)

        self.assertEqual(self.assign(self.beto).status_code, 403)
        self.assertFalse(OrderAssignment.objects.exists())
