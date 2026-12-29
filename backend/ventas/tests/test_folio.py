"""The number of an order: 1, 2, 3… and again from 1 the next day (Eduardo, 2026-12-28).

The database gives it (`supabase/tests/folio_del_dia.sql`); here every page that names an order says
that number and not the code of its id. An order from before the numbers keeps its code.
"""

import datetime
import uuid
from unittest import mock

from django.db import DatabaseError
from django.urls import reverse
from django.utils import timezone

from panel import asistente
from panel.access import PANEL_INVITE_SESSION_KEY, PANEL_SESSION_KEY
from panel.models import ReviewInvite
from ventas.models import PanelOrder
from ventas.tests.support import SalesTestCase
from ventas.tests.test_dashboard import make_order


class NumberOfTheDayTests(SalesTestCase):
    def test_the_folio_is_the_number_and_without_one_it_is_the_code(self):
        self.assertEqual(make_order(daily_number=14).folio, "14")

        old = make_order()
        self.assertEqual(old.folio, str(old.pk)[:8])

    def test_the_board_and_its_ticket_say_the_number(self):
        order = make_order("confirmed", daily_number=14)

        html = self.client.get(reverse("orders:board")).content.decode()

        self.assertIn('<span class="tp__numero tabular-nums">#14</span>', html)
        self.assertIn("Pedido #14</h3>", html)
        self.assertNotIn(f"#{order.short_id}", html)

    def test_the_history_says_the_number_next_to_the_date(self):
        order = make_order("delivered", daily_number=14)

        html = self.client.get(reverse("orders:board")).content.decode()
        row = html.split(f'data-historial-row="{order.pk}"', 1)[1].split("</tr>", 1)[0]

        self.assertIn(">#14</a>", row)
        self.assertIn(timezone.localtime(order.created_at).strftime("%d/%m/%Y"), row)

    def test_the_page_of_the_order_says_the_number_and_keeps_the_code(self):
        order = make_order("confirmed", name="", daily_number=14)

        response = self.client.get(reverse("ventas:pedido_detalle", args=[order.pk]))

        self.assertContains(response, "<title>Pedido 14 ·")
        self.assertContains(response, "#14")
        self.assertContains(response, f"Código {order.short_id}")

    def test_the_kitchen_ticket_says_the_number(self):
        order = make_order("confirmed", daily_number=14)

        response = self.client.get(reverse("orders:comanda", args=[order.pk]))

        self.assertContains(response, 'Comanda <span class="folio">14</span>')
        self.assertNotContains(response, f">{order.short_id}<")


class CounterSaleTests(SalesTestCase):
    def folio_of(self, order_id):
        from ventas.views.mostrador import _folio

        return _folio(order_id)

    def test_the_sale_answers_with_the_number_the_ticket_prints(self):
        self.assertEqual(self.folio_of(make_order(daily_number=14).pk), "14")

    def test_a_number_that_cannot_be_read_never_breaks_a_stored_sale(self):
        order = make_order(daily_number=14)

        with (
            mock.patch.object(PanelOrder.objects, "only", side_effect=DatabaseError("down")),
            self.assertLogs("ventas.mostrador", "WARNING"),
        ):
            self.assertEqual(self.folio_of(order.pk), order.short_id)


class AskByNumberTests(SalesTestCase):
    def setUp(self):
        super().setUp()
        yesterday = timezone.now() - datetime.timedelta(days=1)
        make_order("delivered", "Ana Montes", daily_number=14, created_at=yesterday)
        self.today = make_order("pending", "Beto Salas", total="250.00", daily_number=14)
        make_order("confirmed", "Carla Nava", daily_number=15)
        missing = [{"product_id": 0, "short_qty": "2.000", "product_name": "Arrachera"}]
        make_order("confirmed", "Dora Luna", daily_number=16, second_batch=True, shortfalls=missing)

    def test_the_assistant_finds_the_newest_order_with_that_number(self):
        for question in (
            "la cuenta del pedido #14",
            "¿cuánto debe el pedido 14?",
            "la cuenta del pedido número 14",
            "#14",
        ):
            with self.subTest(question=question):
                answer = asistente.reply(question)
                self.assertEqual(answer.text, "Beto Salas: por cobrar $250.00 de 1 pedido.")
                self.assertIn(str(self.today.pk), answer.rows[0].url)

    def test_a_number_nobody_has_says_so(self):
        self.assertEqual(asistente.reply("#99").text, "No encontré el pedido #99.")

    def test_a_review_invite_never_learns_who_a_customer_is(self):
        # The numbers start at 1 every day: without this an invite could ask for them one by one.
        def ask(question):
            address = reverse("panel:asistente_mensaje")
            headers = {"X-Requested-With": "XMLHttpRequest"}
            return self.client.post(address, {"pregunta": question}, headers=headers)

        accounts = ("#14", "la cuenta del pedido 14", "444 123 4567")
        lists = {
            "¿quién me debe?": ("Beto Salas", "#14"),
            "¿cómo van los pedidos?": ("Carla Nava", "#15"),
            "¿qué pedidos esperan mercancía?": ("Dora Luna", "#16"),
        }
        for question in accounts:
            self.assertNotContains(ask(question), "solo las ve")
        for question, (name, _) in lists.items():
            self.assertContains(ask(question), name)

        session = self.client.session
        invite, _ = ReviewInvite.issue(
            label="una visita", supabase_user_id=uuid.UUID(session[PANEL_SESSION_KEY]), days=1
        )
        session[PANEL_INVITE_SESSION_KEY] = str(invite.pk)
        session.save()

        for question in accounts:
            with self.subTest(question=question):
                answer = ask(question)
                self.assertContains(answer, asistente.ACCOUNTS_CLOSED)
                self.assertNotContains(answer, "Beto Salas")
        for question, (name, number) in lists.items():
            with self.subTest(question=question):
                answer = ask(question)
                self.assertContains(answer, number)
                self.assertNotContains(answer, name)

    def test_a_phone_is_never_read_as_a_number_of_the_day(self):
        answer = asistente.reply("la cuenta del pedido 444 123 4567")

        self.assertIn("no tiene pedidos", answer.text)
