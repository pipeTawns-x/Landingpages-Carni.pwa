"""Round 3 of the Agenda (R6): a month calendar with notes and reminders, a bell in the frame
and a WhatsApp channel behind an interface.

Everything goes through the public interface: the board page, the POST doors under
`agenda/nota/`, the context of the bell and the `enviar_recordatorios` command. Nothing is sent
for real: the HTTP call of the WhatsApp channel is mocked.
"""

import datetime
import http.client
import json
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.db import DatabaseError
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from panel.models import AgendaNote
from panel.tests import sign_in_as_panel_admin
from ventas.tests.support import SalesTestCase

HOOK = "https://n8n.example.test/webhook/recordatorios"


def note(title="Llamar al proveedor", day=None, **extra):
    return AgendaNote.objects.create(
        title=title, date=day or timezone.localdate(), created_by="staff-1", **extra
    )


def past(minutes=5):
    return timezone.now() - datetime.timedelta(minutes=minutes)


def future(minutes=60):
    return timezone.now() + datetime.timedelta(minutes=minutes)


class AgendaActionsTests(SalesTestCase):
    def create(self, **data):
        base = {"title": "Pedir hielo", "date": "2026-03-10", "mes": "2026-03", "dia": "2026-03-10"}
        return self.client.post(reverse("panel:agenda_crear"), {**base, **data})

    def test_create_without_reminder_leaves_it_empty(self):
        self.create()
        saved = AgendaNote.objects.get()
        self.assertIsNone(saved.remind_at)
        self.assertFalse(saved.whatsapp)

    def test_done_toggles_the_note(self):
        item = note()
        url = reverse("panel:agenda_hecha", args=[item.pk])
        self.client.post(url, {"mes": "2026-03"})
        item.refresh_from_db()
        self.assertTrue(item.done)
        self.client.post(url)
        item.refresh_from_db()
        self.assertFalse(item.done)

    def test_delete_removes_the_note(self):
        item = note()
        response = self.client.post(reverse("panel:agenda_borrar", args=[item.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(AgendaNote.objects.exists())

    def test_unknown_note_is_a_404(self):
        self.assertEqual(
            self.client.post(reverse("panel:agenda_borrar", args=[999])).status_code, 404
        )
        self.assertEqual(
            self.client.post(reverse("panel:agenda_hecha", args=[999])).status_code, 404
        )

    def test_get_is_refused(self):
        item = note()
        for name, args in (
            ("agenda_crear", []),
            ("agenda_hecha", [item.pk]),
            ("agenda_borrar", [item.pk]),
        ):
            self.assertEqual(self.client.get(reverse(f"panel:{name}", args=args)).status_code, 405)

    def test_csrf_is_enforced(self):
        strict = Client(enforce_csrf_checks=True)
        sign_in_as_panel_admin(strict)
        response = strict.post(reverse("panel:agenda_crear"), {"title": "x", "date": "2026-03-10"})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(AgendaNote.objects.exists())

    def test_the_page_form_carries_a_csrf_token(self):
        self.assertContains(self.client.get(reverse("orders:board")), "csrfmiddlewaretoken")


class AgendaAuthTests(TestCase):
    def test_anonymous_cannot_write(self):
        item = note()
        for name, args in (
            ("agenda_crear", []),
            ("agenda_hecha", [item.pk]),
            ("agenda_borrar", [item.pk]),
        ):
            response = self.client.post(
                reverse(f"panel:{name}", args=args), {"title": "x", "date": "2026-03-10"}
            )
            self.assertEqual(response.status_code, 302)
            self.assertEqual(response["Location"], reverse("panel:acceso"))
        item.refresh_from_db()
        self.assertFalse(item.done)
        self.assertEqual(AgendaNote.objects.count(), 1)


class BellTests(SalesTestCase):
    def bell(self):
        return self.client.get(reverse("panel:inicio")).context["agenda_campana"]

    def test_counts_only_due_and_open_reminders(self):
        note("vencido", remind_at=past())
        note("hecho", remind_at=past(), done=True)
        note("futuro", remind_at=future())
        note("sin aviso")
        bell = self.bell()
        self.assertEqual(bell["count"], 1)
        self.assertEqual([n.title for n in bell["items"]], ["vencido"])

    def test_the_popover_lists_them_with_a_link_to_the_day(self):
        note("vencido", day=datetime.date(2026, 3, 10), remind_at=past())
        response = self.client.get(reverse("panel:inicio"))
        self.assertContains(response, "popover")
        self.assertContains(response, "?mes=2026-03&amp;dia=2026-03-10#agenda")

    def test_no_reminders_means_no_badge(self):
        self.assertEqual(self.bell()["count"], 0)

    def test_a_store_that_cannot_be_read_leaves_the_bell_empty_and_the_page_open(self):
        with mock.patch.object(AgendaNote, "objects") as notes:
            notes.filter.side_effect = DatabaseError("down")
            response = self.client.get(reverse("panel:mas"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["agenda_campana"]["count"], 0)

    def test_bell_is_cheap(self):
        for index in range(8):
            note(f"n{index}", remind_at=past())
        self.client.get(reverse("panel:inicio"))
        with self.assertNumQueries(self._expected_queries()):
            self.client.get(reverse("panel:inicio"))

    def _expected_queries(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        with CaptureQueriesContext(connection) as ctx:
            self.client.get(reverse("panel:inicio"))
        agenda = [q for q in ctx.captured_queries if "panel_agendanote" in q["sql"]]
        self.assertLessEqual(len(agenda), 2)
        return len(ctx.captured_queries)


class EnviarRecordatoriosTests(TestCase):
    def run_command(self):
        out = StringIO()
        call_command("enviar_recordatorios", stdout=out)
        return out.getvalue()

    def test_sends_each_due_reminder_once(self):
        item = note(remind_at=past())
        note("futuro", remind_at=future())
        note("hecho", remind_at=past(), done=True)
        self.assertIn("1", self.run_command())
        item.refresh_from_db()
        self.assertIsNotNone(item.sent_at)
        first = item.sent_at
        self.run_command()
        item.refresh_from_db()
        self.assertEqual(item.sent_at, first)

    def test_whatsapp_is_a_no_op_when_the_setting_is_empty(self):
        item = note(remind_at=past(), whatsapp=True)
        with (
            override_settings(REMINDERS_WHATSAPP_WEBHOOK_URL=""),
            mock.patch("panel.recordatorios.urlopen") as http,
        ):
            output = self.run_command()
        http.assert_not_called()
        self.assertIn("sin conectar", output)
        item.refresh_from_db()
        self.assertIsNone(item.sent_at)

    def test_whatsapp_posts_the_payload_when_connected(self):
        item = note(
            "Pagar luz",
            day=datetime.date(2026, 3, 10),
            remind_at=past(),
            whatsapp=True,
            body="Antes del 15",
        )
        with (
            override_settings(REMINDERS_WHATSAPP_WEBHOOK_URL=HOOK),
            mock.patch("panel.recordatorios.urlopen") as http,
        ):
            http.return_value.__enter__.return_value.status = 200
            self.run_command()
            self.run_command()
        self.assertEqual(http.call_count, 1)
        request = http.call_args.args[0]
        self.assertEqual(request.full_url, HOOK)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        payload = json.loads(request.data)
        self.assertEqual(payload["id"], item.pk)
        self.assertEqual(payload["title"], "Pagar luz")
        self.assertEqual(payload["body"], "Antes del 15")
        self.assertEqual(payload["date"], "2026-03-10")
        self.assertIn("remind_at", payload)
        item.refresh_from_db()
        self.assertIsNotNone(item.sent_at)

    def test_a_failed_post_leaves_the_reminder_pending(self):
        item = note(remind_at=past(), whatsapp=True)
        with (
            override_settings(REMINDERS_WHATSAPP_WEBHOOK_URL=HOOK),
            mock.patch("panel.recordatorios.urlopen", side_effect=OSError("down")),
        ):
            self.run_command()
        item.refresh_from_db()
        self.assertIsNone(item.sent_at)

    def test_a_note_without_whatsapp_never_calls_the_webhook(self):
        item = note(remind_at=past())
        with (
            override_settings(REMINDERS_WHATSAPP_WEBHOOK_URL=HOOK),
            mock.patch("panel.recordatorios.urlopen") as http,
        ):
            self.run_command()
        http.assert_not_called()
        item.refresh_from_db()
        self.assertIsNotNone(item.sent_at)

    def test_webhook_must_be_http(self):
        item = note(remind_at=past(), whatsapp=True)
        with (
            override_settings(REMINDERS_WHATSAPP_WEBHOOK_URL="file:///etc/passwd"),
            mock.patch("panel.recordatorios.urlopen") as http,
        ):
            self.run_command()
        http.assert_not_called()
        item.refresh_from_db()
        self.assertIsNone(item.sent_at)


class _Ok:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@override_settings(REMINDERS_WHATSAPP_WEBHOOK_URL=HOOK)
class ReminderSenderHardeningTests(TestCase):
    def test_two_overlapping_runs_send_one_whatsapp(self):
        note("Pagar al proveedor", remind_at=past(), whatsapp=True)
        sends = []

        def webhook(request, timeout):
            sends.append(json.loads(request.data))
            if len(sends) == 1:
                # A second scheduler run starts while the first one waits on the webhook.
                call_command("enviar_recordatorios", stdout=StringIO())
            return _Ok()

        with mock.patch("panel.recordatorios.urlopen", side_effect=webhook):
            call_command("enviar_recordatorios", stdout=StringIO())
        self.assertEqual(len(sends), 1)

    def test_a_failed_send_releases_the_claim_for_a_later_run(self):
        item = note(remind_at=past(), whatsapp=True)
        with mock.patch("panel.recordatorios.urlopen", side_effect=OSError("down")):
            call_command("enviar_recordatorios", stdout=StringIO())
        item.refresh_from_db()
        self.assertIsNone(item.sent_at)
        with mock.patch("panel.recordatorios.urlopen", return_value=_Ok()) as http_call:
            call_command("enviar_recordatorios", stdout=StringIO())
        self.assertEqual(http_call.call_count, 1)

    def test_a_malformed_webhook_answer_does_not_stop_the_other_reminders(self):
        first = note("Con WhatsApp", remind_at=past(10), whatsapp=True)
        second = note("Solo panel", remind_at=past(5))
        with mock.patch(
            "panel.recordatorios.urlopen", side_effect=http.client.BadStatusLine("garbage")
        ):
            call_command("enviar_recordatorios", stdout=StringIO())
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertIsNone(first.sent_at)
        self.assertIsNotNone(second.sent_at)

    def test_a_channel_that_breaks_gives_the_reminder_back_and_does_not_stop_the_others(self):
        broken = note("Con WhatsApp", remind_at=past(10), whatsapp=True)
        other = note("Solo panel", remind_at=past(5))
        with mock.patch("panel.recordatorios.WhatsAppChannel.send", side_effect=RuntimeError("x")):
            call_command("enviar_recordatorios", stdout=StringIO())
        broken.refresh_from_db()
        other.refresh_from_db()
        self.assertIsNone(broken.sent_at)
        self.assertIsNotNone(other.sent_at)

    def test_only_https_counts_as_connected(self):
        from panel.recordatorios import WhatsAppChannel

        with override_settings(REMINDERS_WHATSAPP_WEBHOOK_URL="http://n8n.example.test/x"):
            self.assertFalse(WhatsAppChannel().connected())
        self.assertTrue(WhatsAppChannel().connected())

    def test_redirects_are_refused(self):
        from urllib.request import Request

        from panel.recordatorios import NoRedirects

        with self.assertRaises(Exception):  # noqa: B017 (any error: the call is dropped)
            NoRedirects().redirect_request(
                Request(HOOK), None, 302, "Found", {}, "https://elsewhere.test/"
            )


class AgendaMonthBoundsTests(SalesTestCase):
    def test_the_last_supported_month_renders(self):
        response = self.client.get(reverse("orders:board") + "?mes=9999-12")
        self.assertEqual(response.status_code, 200)
