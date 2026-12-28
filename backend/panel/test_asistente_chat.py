"""The chat of the Asistente: it answers with the data of the store, by rules and with no AI model.

Eduardo, 2026-12-22: «debe de formar parte de la vista asistente», and earlier the same day «dame
la cuenta para cobrarle del usuario, número de WhatsApp». The phone identifies a customer, never
the name.
"""

import datetime
from decimal import Decimal
from unittest import mock

from django.db import DatabaseError, models
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from inventory.models import Product
from panel import asistente
from panel.models import AgendaNote
from ventas.tests.support import SalesTestCase
from ventas.tests.test_dashboard import make_order

AJAX = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}


class ChatTestCase(SalesTestCase):
    def setUp(self):
        super().setUp()
        self.bistec, self.molida = self.store["bistec"], self.store["molida"]
        Product.objects.filter(pk=self.bistec.pk).update(stock=Decimal("12.5"))

    def sale(self, product, total, status="confirmed", name="Lupita", phone=None, **fields):
        order = make_order(status, name, total, **fields)
        order.lines = [
            {
                "product_id": product.pk,
                "product_name": product.name,
                "quantity_kg": "2",
                "subtotal": total,
            }
        ]
        order.customer_phone = phone
        models.Model.save(order, update_fields=["lines", "customer_phone"])
        return order

    def ask(self, question, previous=""):
        return asistente.reply(question, previous)


class SalesQuestionTests(ChatTestCase):
    def setUp(self):
        super().setUp()
        now = timezone.now()
        self.sale(self.bistec, "400.00")
        self.sale(self.molida, "280.00")
        self.sale(self.bistec, "1000.00", status="pending")  # not charged yet: not a sale
        self.sale(self.bistec, "90.50", created_at=now - datetime.timedelta(days=1))

    def test_it_tells_the_sales_of_a_day(self):
        answer = self.ask("¿Cuánto vendimos hoy?")

        self.assertEqual(answer.text, "Hoy van $680.00 en 2 pedidos, $340.00 en promedio.")
        self.assertEqual([row.name for row in answer.rows], ["Bistec", "Molida"])

    def test_a_follow_up_asks_the_same_about_another_day(self):
        first = self.ask("¿Cuánto vendimos hoy?")
        second = self.ask("¿Y ayer?", first.about)

        self.assertEqual(second.text, "Ayer fueron $90.50 en 1 pedido.")
        self.assertIn("$770.50", self.ask("y esta semana", second.about).text)

    def test_it_tells_what_one_product_sold(self):
        answer = self.ask("cuánto vendimos de molida hoy")

        self.assertEqual(answer.text, "Hoy, Molida: $280.00.")
        self.assertEqual(answer.rows[0].note, "2 kg en 1 pedido")

    def test_the_best_sellers_come_in_order(self):
        answer = self.ask("¿Qué se vende más?")

        self.assertIn("últimos 7 días", answer.text)
        self.assertEqual([row.name for row in answer.rows], ["Bistec", "Molida"])
        self.assertEqual(answer.rows[0].value, "$490.50")

    def test_a_day_without_sales_says_so(self):
        first = self.ask("ventas de hoy").about
        with mock.patch.object(
            asistente.timezone,
            "localdate",
            return_value=timezone.localdate() + datetime.timedelta(days=9),
        ):
            self.assertEqual(self.ask("ventas de hoy", first).text, "Hoy todavía no hay ventas.")


class AccountTests(ChatTestCase):
    PHONE = "+52 444 123 4567"

    def setUp(self):
        super().setUp()
        self.owed = self.sale(self.bistec, "589.00", "pending", "Lupita Reyes", self.PHONE)
        self.sale(self.molida, "140.00", "delivered", "Lupita Reyes", "4441234567")
        self.sale(self.molida, "75.00", "cancelled", "Lupita Reyes", "4441234567")
        self.sale(self.molida, "999.00", "pending", "Lupita Reyes", "4449990000")

    def test_the_phone_gives_the_account_of_the_customer(self):
        for question in (
            "Dame la cuenta del 444 123 4567",
            "¿cuánto debe +52 (444) 123-4567?",
            "4441234567",
        ):
            with self.subTest(question=question):
                answer = self.ask(question)
                self.assertEqual(answer.text, "Lupita Reyes: por cobrar $589.00 de 1 pedido.")
                self.assertEqual(len(answer.rows), 3)
                self.assertTrue(answer.rows[0].alert)
                self.assertIn(str(self.owed.pk), answer.rows[0].url)

    def test_the_number_of_an_order_gives_that_order(self):
        answer = self.ask(f"la cuenta del pedido #{self.owed.short_id}")

        self.assertEqual(answer.text, "Lupita Reyes: por cobrar $589.00 de 1 pedido.")
        self.assertEqual(len(answer.rows), 1)

    def test_a_name_is_not_enough(self):
        answer = self.ask("dame la cuenta de Lupita Reyes")

        self.assertIn("teléfono", answer.text)
        self.assertEqual(answer.rows, [])

    def test_a_customer_with_everything_paid(self):
        self.owed.status = "delivered"
        models.Model.save(self.owed, update_fields=["status"])

        self.assertEqual(
            self.ask("cuenta 4441234567").text,
            "Lupita Reyes no debe nada. Lleva 2 compras por $729.00.",
        )

    def test_a_phone_with_no_orders_never_shows_whole(self):
        answer = self.ask("cuenta del 444 555 8899")

        self.assertIn("8899", answer.text)
        self.assertNotIn("555", answer.text)

    def test_what_is_still_to_charge(self):
        answer = self.ask("¿qué falta por cobrar?")

        self.assertEqual(answer.text, "Por cobrar: $1,588.00 en 2 pedidos.")


class StoreQuestionTests(ChatTestCase):
    def test_a_product_shows_its_price_and_its_stock(self):
        for question in ("¿Cuánto cuesta el bistec?", "¿cuántos bisteces quedan?", "BISTEC"):
            with self.subTest(question=question):
                (row,) = self.ask(question).rows
                self.assertEqual((row.name, row.value), ("Bistec", "$200.00 / kg"))
                self.assertEqual(row.note, "12.5 kg en stock")

    def test_the_closest_name_wins(self):
        meat = self.store["meat"]
        for name in ("Costilla de Cerdo", "Chuleta de Cerdo"):
            Product.objects.create(category=meat, name=name, price_per_kg=Decimal("150"))

        rows = self.ask("precio de la costilla de cerdo").rows

        self.assertEqual([row.name for row in rows], ["Costilla de Cerdo"])
        self.assertEqual(rows[0].note, "Sin stock")
        self.assertTrue(rows[0].alert)

    def test_it_tells_what_to_restock(self):
        answer = self.ask("¿Qué falta por reponer?")

        self.assertEqual(answer.text, "2 productos por reponer, 2 ya sin stock.")
        self.assertEqual({row.name for row in answer.rows}, {"Molida", "Camiseta"})

    def test_it_tells_how_the_orders_go(self):
        # Late counts open hours only: an order of yesterday is still on time on a Sunday.
        old = timezone.now() - datetime.timedelta(days=7)
        self.sale(self.bistec, "400.00", name="Atrasada", created_at=old)
        self.sale(self.bistec, "400.00", status="ready", name="Lista")
        self.sale(self.bistec, "400.00", status="delivered", name="Entregada")

        answer = self.ask("¿Cómo van los pedidos?")

        self.assertEqual(answer.text, "Hay 2 pedidos abiertos y 1 va atrasado.")
        self.assertEqual([row.name for row in answer.rows], ["Atrasada", "Lista"])
        self.assertEqual([row.alert for row in answer.rows], [True, False])

    def test_with_no_open_orders_it_says_so(self):
        self.assertEqual(self.ask("pedidos").text, "No hay pedidos abiertos.")

    def test_a_question_it_does_not_know_says_what_it_can_do(self):
        answer = self.ask("¿quién ganó el partido?")

        self.assertIn("todavía no", answer.text)
        self.assertTrue(answer.asks)

    def test_when_the_data_cannot_be_read_it_says_so(self):
        with mock.patch("panel.asistente.sales_by_cut", side_effect=DatabaseError):
            self.assertIn("No pude leer", self.ask("ventas de hoy").text)

    def test_nothing_asked_is_a_greeting(self):
        for question in ("", "   ", "hola"):
            with self.subTest(question=question):
                self.assertTrue(self.ask(question).asks)


class AgendaQuestionTests(ChatTestCase):
    def test_an_order_by_phone_is_proposed_and_not_saved(self):
        today = timezone.localdate()
        for phrase in (
            "Agenda 3 kg de arrachera para la señora Lupita mañana a las 2",
            "3 kg de arrachera para la señora Lupita mañana a las 2",
        ):
            with self.subTest(phrase=phrase):
                draft = self.ask(phrase).draft
                self.assertEqual(draft.title, "3 kg de arrachera para la señora Lupita")
                self.assertEqual(draft.action, reverse("panel:agenda_crear"))
                fields = dict(draft.fields)
                self.assertEqual(fields["date"], (today + datetime.timedelta(days=1)).isoformat())
                self.assertEqual(fields["time"], "14:00")
        self.assertFalse(AgendaNote.objects.exists())

    def test_a_verb_with_nothing_after_it_asks_what(self):
        answer = self.ask("agéndame")

        self.assertIsNone(answer.draft)
        self.assertIn("día", answer.text)

    def test_it_reads_the_agenda_of_a_day(self):
        tomorrow = timezone.localdate() + datetime.timedelta(days=1)
        AgendaNote.objects.create(title="Junta con el proveedor", date=tomorrow)

        for question in ("¿Qué hay mañana?", "agenda de mañana", "pendientes de mañana"):
            with self.subTest(question=question):
                answer = self.ask(question)
                self.assertIn("1 pendiente", answer.text)
                self.assertEqual(answer.rows[0].name, "Junta con el proveedor")


class MoveNoteTests(ChatTestCase):
    """«inclusive el asistente pueda moverla» (Eduardo, 2026-12-22)."""

    def setUp(self):
        super().setUp()
        self.today = timezone.localdate()
        self.note = AgendaNote.objects.create(
            title="Junta con el proveedor",
            date=self.today + datetime.timedelta(days=1),
            time=datetime.time(10),
            remind_at=timezone.make_aware(
                datetime.datetime.combine(self.today + datetime.timedelta(days=1), datetime.time(9))
            ),
            sent_at=timezone.now(),
        )
        AgendaNote.objects.create(title="Pagar la luz", date=self.today)

    def test_it_proposes_the_new_day_and_keeps_the_hour(self):
        draft = self.ask("mueve la junta con el proveedor a pasado mañana").draft

        self.assertEqual(draft.action, reverse("panel:agenda_mover", args=[self.note.pk]))
        day = (self.today + datetime.timedelta(days=2)).isoformat()
        self.assertEqual(dict(draft.fields), {"date": day, "time": "10:00"})
        self.note.refresh_from_db()
        self.assertEqual(self.note.date, self.today + datetime.timedelta(days=1))

    def test_with_only_an_hour_it_keeps_the_day(self):
        draft = self.ask("cambia la junta a las 5 de la tarde").draft

        self.assertEqual(dict(draft.fields), {"date": self.note.date.isoformat(), "time": "17:00"})

    def test_it_can_delete_it_or_mark_it_done(self):
        for phrase, name, button in (
            ("borra la junta", "panel:agenda_borrar", "Borrar"),
            ("cancela la junta con el proveedor", "panel:agenda_borrar", "Borrar"),
            ("ya quedó la junta", "panel:agenda_hecha", "Ya quedó"),
        ):
            with self.subTest(phrase=phrase):
                draft = self.ask(phrase).draft
                self.assertEqual(draft.action, reverse(name, args=[self.note.pk]))
                self.assertEqual(draft.button, button)
        self.assertEqual(AgendaNote.objects.count(), 2)

    def test_what_it_cannot_find_or_place_it_asks(self):
        self.assertIsNone(self.ask("mueve la fiesta al viernes").draft)
        self.assertIn("No encontré", self.ask("mueve la fiesta al viernes").text)
        self.assertIn("día", self.ask("mueve la junta").text)
        AgendaNote.objects.create(title="Junta del equipo", date=self.today)
        answer = self.ask("mueve la junta a mañana")
        self.assertIsNone(answer.draft)
        self.assertEqual(len(answer.rows), 2)

    def test_the_door_moves_the_note_and_its_reminder(self):
        day = self.today + datetime.timedelta(days=3)
        url = reverse("panel:agenda_mover", args=[self.note.pk])
        response = self.client.post(url, {"date": day.isoformat(), "time": "12:30"}, **AJAX)

        self.assertContains(response, "Junta con el proveedor")
        self.note.refresh_from_db()
        self.assertEqual((self.note.date, self.note.time), (day, datetime.time(12, 30)))
        local = timezone.localtime(self.note.remind_at)
        self.assertEqual((local.date(), local.time()), (day, datetime.time(11, 30)))
        self.assertIsNone(self.note.sent_at)

    def test_the_door_refuses_a_day_that_is_not_one(self):
        url = reverse("panel:agenda_mover", args=[self.note.pk])

        self.assertEqual(self.client.post(url, {"date": "ayer"}, **AJAX).status_code, 422)
        self.assertRedirects(
            self.client.post(url, {"date": "ayer"}),
            reverse("panel:asistente") + "#agenda",
            fetch_redirect_response=False,
        )
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_a_note_without_reminder_stays_without_one(self):
        AgendaNote.objects.filter(pk=self.note.pk).update(remind_at=None)
        url = reverse("panel:agenda_mover", args=[self.note.pk])
        self.client.post(url, {"date": self.today.isoformat(), "time": ""})

        self.note.refresh_from_db()
        self.assertEqual((self.note.date, self.note.time), (self.today, None))
        self.assertIsNone(self.note.remind_at)


class ChatViewTests(ChatTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("panel:asistente_mensaje")

    def test_the_script_gets_the_answer_alone(self):
        response = self.client.post(self.url, {"pregunta": "¿Cuánto cuesta el bistec?"}, **AJAX)
        html = response.content.decode()

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("<html", html)
        self.assertIn("$200.00 / kg", html)
        self.assertIn("data-antes=", html)

    def test_without_the_script_the_page_answers(self):
        response = self.client.post(self.url, {"pregunta": "¿Cuánto cuesta el bistec?"})

        self.assertTemplateUsed(response, "panel/asistente.html")
        self.assertContains(response, "¿Cuánto cuesta el bistec?")
        self.assertContains(response, "$200.00 / kg")

    def test_a_suggested_question_travels_in_its_own_field(self):
        response = self.client.post(
            self.url, {"pregunta": "", "sugerida": "¿Qué falta por reponer?"}, **AJAX
        )

        self.assertContains(response, "por reponer")

    def test_what_is_typed_is_never_read_as_html(self):
        response = self.client.post(self.url, {"pregunta": "<script>alert(1)</script>"})

        self.assertNotContains(response, "<script>alert(1)")
        self.assertContains(response, "&lt;script&gt;alert(1)")

    def test_a_draft_can_be_saved_from_the_answer(self):
        html = self.client.post(
            self.url, {"pregunta": "agenda junta mañana a las 10"}, **AJAX
        ).content.decode()
        tomorrow = timezone.localdate() + datetime.timedelta(days=1)

        self.assertIn(f'action="{reverse("panel:agenda_crear")}"', html)
        self.assertIn(f'name="date" value="{tomorrow.isoformat()}"', html)
        self.assertIn('name="time" value="10:00"', html)

    def test_only_the_admin_and_only_by_post(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        anonymous = Client().post(self.url, {"pregunta": "ventas de hoy"}, **AJAX)
        self.assertEqual(anonymous.status_code, 302)
        guarded = Client(enforce_csrf_checks=True)
        guarded.cookies = self.client.cookies
        self.assertEqual(guarded.post(self.url, {"pregunta": "hola"}).status_code, 403)

    def test_the_agenda_saves_a_note_for_the_script_without_leaving_the_chat(self):
        data = {"title": "Junta", "kind": "nota", "date": timezone.localdate().isoformat()}
        response = self.client.post(reverse("panel:agenda_crear"), data, **AJAX)

        self.assertContains(response, "Quedó en la agenda: Junta")
        self.assertEqual(AgendaNote.objects.count(), 1)
        refused = self.client.post(reverse("panel:agenda_crear"), {**data, "title": ""}, **AJAX)
        self.assertContains(refused, "Escribe qué hay que hacer", status_code=422)
        self.assertEqual(AgendaNote.objects.count(), 1)
