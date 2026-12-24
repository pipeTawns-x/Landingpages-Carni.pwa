"""The Agenda of the Asistente: a calendar with the orders to deliver and the notes of the admin.

Eduardo, 2026-12-22: «desde el asistente, una sección de agenda […] como una aplicación de
calendario común y corriente». The POST doors of a note and the bell are in test_agenda_ronda3.py.
"""

import datetime
import re
from unittest import mock

from django.db import models
from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone

from inventory.models import Product
from panel import agenda, views_secciones
from panel.models import AgendaNote
from ventas.tests.support import SalesTestCase, messages_of
from ventas.tests.test_activity import sale
from ventas.tests.test_dashboard import make_order

TUESDAY = datetime.date(2026, 12, 22)


class PhraseTests(SimpleTestCase):
    """A phrase becomes the fields of a note with rules of the server: no text leaves it."""

    CASES = (
        ("3 kg de arrachera para la señora Lupita, el jueves a las 2",
         "pedido", "2026-12-24", "14:00", "3 kg de arrachera para la señora Lupita"),
        ("Recuérdame publicar el video del Paquete Uno mañana a las 9 de la mañana",
         "anuncio", "2026-12-23", "09:00", "Publicar el video del Paquete Uno"),
        ("Beto descansa el 24 de diciembre", "personal", "2026-12-24", "", "Beto descansa"),
        ("2 paquetes de tortilla para don Toño hoy 4:30 pm",
         "pedido", "2026-12-22", "16:30", "2 paquetes de tortilla para don Toño"),
        ("pagar la nómina pasado mañana", "personal", "2026-12-24", "", "Pagar la nómina"),
        ("pollo entero para doña Carmen el 5 a las 10 y media",
         "pedido", "2027-01-05", "10:30", "Pollo entero para doña Carmen"),
        ("anuncio de fin de año 31/12 al mediodía",
         "anuncio", "2026-12-31", "12:00", "Anuncio de fin de año"),
        ("llamar al proveedor", "nota", "2026-12-22", "", "Llamar al proveedor"),
        ("junta el martes", "nota", "2026-12-29", "", "Junta"),
    )  # fmt: skip

    def test_it_reads_the_day_the_hour_and_the_kind(self):
        for phrase, kind, day, hour, title in self.CASES:
            with self.subTest(phrase=phrase):
                found = agenda.understand(phrase, TUESDAY)
                self.assertEqual(
                    (
                        found["kind"],
                        found["date"].isoformat(),
                        f"{found['time']:%H:%M}" if found["time"] else "",
                        found["title"],
                    ),
                    (kind, day, hour, title),
                )

    def test_an_hour_or_a_day_that_does_not_exist_stays_in_the_title(self):
        found = agenda.understand("llamar a las 45 el 31 de febrero", TUESDAY)

        self.assertEqual((found["date"], found["time"]), (TUESDAY, None))
        self.assertEqual(found["title"], "Llamar a las 45 el 31 de febrero")


class CalendarTests(SalesTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch("panel.agenda.timezone.localdate", return_value=TUESDAY)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.url = reverse("panel:asistente")

    def note(self, title="Junta", day=TUESDAY, **fields):
        return AgendaNote.objects.create(title=title, date=day, **fields)

    def html(self, **params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def cell(self, html, day):
        """The calendar cell of `day`, as text."""
        found = re.search(rf'<a href="[^"]*dia={day}#agenda".*?</a>', html, re.S)
        return " ".join(re.sub(r"<[^>]+>", " ", found[0]).split())

    def test_the_calendar_is_a_section_of_the_asistente(self):
        html = self.html()

        self.assertIn('<section id="agenda"', html)
        self.assertIn("Sugerencias de hoy", html)
        self.assertIn('<caption class="sr-only">diciembre 2026</caption>', html)

    def test_each_day_shows_its_notes_by_the_hour_and_counts_the_rest(self):
        self.note("Sin hora")
        self.note("Tarde", time=datetime.time(16))
        self.note("Temprano", time=datetime.time(8))
        self.note("Noche", time=datetime.time(20))
        self.note("Otro día", TUESDAY + datetime.timedelta(days=1))

        self.assertEqual(
            self.cell(self.html(), "2026-12-22"), "22 Sin hora 08:00 Temprano 16:00 Tarde +1 más"
        )

    def test_an_open_order_is_on_the_day_it_was_promised_and_a_delivered_one_is_not(self):
        when = timezone.make_aware(datetime.datetime(2026, 12, 22, 9))
        open_one = make_order("confirmed", name="Señora Lupita", created_at=when)
        make_order("delivered", name="Ya entregado", created_at=when)
        html = self.html()

        self.assertIn("Señora Lupita", self.cell(html, "2026-12-22"))
        self.assertNotIn("Ya entregado", html)
        self.assertIn(reverse("ventas:pedido_detalle", args=[open_one.pk]), html)
        self.assertIn("<strong>1 pedido</strong> por entregar", html)

    def test_the_calendar_names_a_customer_the_way_the_store_calls_them(self):
        for name, short in (
            ("Doña Carmen Ortiz", "Doña Carmen"),
            ("don Toño Ramírez Luna", "don Toño"),
            ("Sra. Lupita Hernández", "Sra. Lupita"),
            ("Rafa Montoya", "Rafa"),
            ("Paty", "Paty"),
            ("", "Sin nombre"),
        ):
            with self.subTest(name=name):
                self.assertEqual(agenda.short_name(name), short)

    def test_the_day_of_the_calendar_keeps_the_whole_name_for_whoever_points_at_it(self):
        when = timezone.make_aware(datetime.datetime(2026, 12, 22, 9))
        make_order("confirmed", name="Doña Carmen Ortiz", created_at=when)
        html = self.html()
        month = html[html.index('<table class="calendario"') : html.index("</table>")]

        self.assertRegex(month, r"Doña Carmen\s*</span>")
        self.assertIn('title="Doña Carmen Ortiz"', month)

    def test_a_note_of_the_day_can_be_moved_to_another_day(self):
        note = self.note("Junta", time=datetime.time(10))
        html = self.html()
        door = reverse("panel:agenda_mover", args=[note.pk])
        form = html[html.index(f'action="{door}"') :]
        form = form[: form.index("</form>")]

        self.assertIn('type="date" name="date" value="2026-12-22"', form)
        self.assertIn('type="time" name="time" value="10:00"', form)

        response = self.client.post(door, {"date": "2026-12-24", "time": "11:30"})

        note.refresh_from_db()
        self.assertEqual(
            (note.date, note.time), (datetime.date(2026, 12, 24), datetime.time(11, 30))
        )
        self.assertEqual(response["Location"], agenda.address("2026-12", "2026-12-24"))

    def test_the_orders_that_cannot_be_read_leave_the_notes_in_place(self):
        self.note("Junta")
        with mock.patch("panel.agenda.PanelOrder.objects.filter", side_effect=agenda.DatabaseError):
            self.assertIn("Junta", self.cell(self.html(), "2026-12-22"))

    def test_the_arrows_cross_the_year_and_a_bad_month_is_this_one(self):
        html = self.html(mes="2026-12")
        self.assertIn(
            'href="/panel/asistente/?mes=2027-01#agenda" aria-label="Mes siguiente"', html
        )
        self.assertIn('href="/panel/asistente/?mes=2026-11#agenda" aria-label="Mes anterior"', html)
        for bad in ("2026-13", "x", "1800-01"):
            with self.subTest(month=bad):
                self.assertIn("diciembre 2026</caption>", self.html(mes=bad))

    def test_a_phrase_fills_the_form_and_saves_nothing(self):
        html = self.html(frase="3 kg de arrachera para Lupita, el jueves a las 2")
        form = html[html.index('class="agenda__nuevo" open') :]

        self.assertIn('value="3 kg de arrachera para Lupita"', form)
        self.assertIn('name="date" value="2026-12-24"', form)
        self.assertIn('name="time" value="14:00"', form)
        self.assertRegex(form, r'value="pedido" checked')
        self.assertFalse(AgendaNote.objects.exists())

    def test_a_phrase_is_drawn_as_text(self):
        self.assertNotIn("<b>x</b>", self.html(frase="<b>x</b>"))

    def test_saving_keeps_the_kind_the_hour_and_when_to_remind(self):
        response = self.client.post(
            reverse("panel:agenda_crear"),
            {
                "title": "Anuncio",
                "kind": "anuncio",
                "date": "2026-12-24",
                "time": "10:00",
                "avisar": "60",
            },
        )

        note = AgendaNote.objects.get()
        self.assertEqual(response["Location"], agenda.address("2026-12", "2026-12-24"))
        self.assertEqual((note.kind, note.time), ("anuncio", datetime.time(10)))
        self.assertEqual(timezone.localtime(note.remind_at).strftime("%d %H:%M"), "24 09:00")

    def test_what_is_wrong_is_said_and_nothing_is_saved(self):
        good = {"title": "Junta", "kind": "nota", "date": "2026-12-24", "time": "", "avisar": ""}
        for count, (field, value) in enumerate(
            (
                ("title", " "),
                ("kind", "fiesta"),
                ("date", "2026-02-30"),
                ("time", "25:00"),
                ("avisar", "5"),
            ),
            1,
        ):
            with self.subTest(field=field):
                response = self.client.post(reverse("panel:agenda_crear"), good | {field: value})
                self.assertEqual(len(messages_of(response)), count)
        self.assertFalse(AgendaNote.objects.exists())

    def test_a_visitor_is_sent_to_the_way_in(self):
        self.client.logout()

        self.assertRedirects(
            self.client.get(self.url), reverse("panel:acceso"), fetch_redirect_response=False
        )


class SuggestionTests(SalesTestCase):
    def test_the_names_of_a_card_end_in_a_whole_word_and_say_how_many_are_left(self):
        for names, total, text in (
            (["Alas"], 1, "Alas"),
            (["Alas", "Bistec"], 2, "Alas y Bistec"),
            (["Alas", "Bistec"], 7, "Alas, Bistec y 5 más"),
            (["Bistec de Cerdo para Empanizar", "Chicharrón Prensado"], 34,
             "Bistec de Cerdo para Empanizar y 33 más"),
        ):  # fmt: skip
            with self.subTest(text=text):
                self.assertEqual(views_secciones.name_some(names, total), text)

    def test_what_was_sold_these_days_is_never_among_what_nobody_buys(self):
        def slow():
            found = views_secciones._suggestions(0)
            return [row["text"] for row in found if row["kind"] == "slow_mover"]

        Product.objects.exclude(pk=self.store["bistec"].pk).update(is_active=False)
        self.store["bistec"].stock = 9
        self.store["bistec"].save()
        self.assertEqual(slow(), [f"{self.store['bistec'].name}. Prueba con un descuento."])

        # The order says it was sold, whatever the book of the stock says.
        sale(self.store["bistec"], timezone.now())

        self.assertEqual(slow(), [])

    def test_it_greets_by_the_hour_the_night_included(self):
        for hour, greeting in ((1, "Buenas noches"), (5, "Buenos días"), (11, "Buenos días"),
                               (12, "Buenas tardes"), (18, "Buenas tardes"),
                               (19, "Buenas noches")):  # fmt: skip
            now = timezone.make_aware(datetime.datetime(2026, 12, 22, hour))
            clock = mock.patch("panel.views_secciones.timezone.localtime", return_value=now)
            with self.subTest(hour=hour), clock:
                self.assertEqual(views_secciones._greeting(), greeting)

    def test_the_first_line_only_counts_what_there_is(self):
        def line():
            html = self.client.get(reverse("panel:asistente")).content.decode()
            found = re.search(r'<p class="chat__hoy">(.*?)</p>', html, re.S).group(1)
            return " ".join(re.sub(r"<[^>]+>", "", found).split())

        self.assertEqual(line(), "No hay pedidos por entregar.")
        make_order("confirmed")
        self.assertEqual(line(), "Tienes 1 pedido por entregar.")
        AgendaNote.objects.create(title="Junta", date=timezone.localdate())
        self.assertEqual(line(), "Tienes 1 pedido por entregar y 1 pendiente hoy en la agenda.")

    def test_many_products_to_restock_are_one_card_that_goes_to_the_inventory(self):
        for product in self.store.values():
            if hasattr(product, "stock"):
                product.stock = 0
                models.Model.save(product, update_fields=["stock"])
        html = self.client.get(reverse("panel:asistente")).content.decode()

        self.assertIn("3 productos por reponer", html)
        self.assertEqual(html.count("por reponer</strong>"), 1)
        self.assertIn('href="/panel/inventario/?estado=agotado"', html)
