"""The delivery window runs in opening hours, and every page counts the same late orders.

Before, an order paid at 20:51 was promised for 00:51, with the store closed, and it was late all
night. And the board left out the orders that wait for stock, so it said 3 late while the home,
the deliveries and the Asistente said 4.
"""

import datetime
import re
from decimal import Decimal
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.html import strip_tags

from inventory.stock_support import create_product
from ventas.negocio import Schedule
from ventas.tests.support import SalesTestCase, never_closes
from ventas.tests.test_dashboard import make_order
from ventas.tests.test_segundo_lote import second_lot_order
from ventas.ventana import DeliveryWindow

# Monday to Saturday from 8:00 to 17:00. The 21st of December 2026 is a Monday.
STORE = Schedule("123456", datetime.time(8), datetime.time(17))


def at(day, clock):
    hour, minute = map(int, clock.split(":"))
    return timezone.make_aware(datetime.datetime(2026, 12, day, hour, minute))


def window(now, hours=4, schedule=STORE):
    return DeliveryWindow(hours, schedule, now)


def paid(moment, status="confirmed"):
    return SimpleNamespace(created_at=moment, status=status)


class PromisedTimeTests(SimpleTestCase):
    def test_the_hours_run_only_while_the_store_is_open(self):
        for name, created, promised in (
            ("in the morning", at(21, "09:00"), at(21, "13:00")),
            ("just in time to close", at(21, "13:00"), at(21, "17:00")),
            ("it goes on the next day", at(21, "15:00"), at(22, "10:00")),
            ("at night", at(21, "20:51"), at(22, "12:00")),
            ("before opening", at(21, "05:30"), at(21, "12:00")),
            ("over a closed Sunday", at(26, "16:00"), at(28, "11:00")),
        ):
            with self.subTest(name):
                self.assertEqual(window(at(21, "08:00")).promised_at(created), promised)

    def test_a_long_window_takes_several_days(self):
        found = window(at(21, "08:00"), hours=20)

        self.assertEqual(found.promised_at(at(21, "08:00")), at(23, "10:00"))

    def test_a_schedule_that_never_opens_counts_the_plain_hours(self):
        for broken in (Schedule("", *STORE[1:]), Schedule("1", STORE.closes, STORE.opens)):
            with self.subTest(broken):
                found = window(at(21, "20:00"), schedule=broken)

                self.assertEqual(found.promised_at(at(21, "09:00")), at(21, "13:00"))
                self.assertEqual(found.late_since, at(21, "16:00"))


class OpenTests(SimpleTestCase):
    def test_it_is_open_from_the_opening_hour_until_it_closes(self):
        for name, now, expected in (
            ("before opening", at(21, "07:59"), False),
            ("it opens", at(21, "08:00"), True),
            ("the last minute", at(21, "16:59"), True),
            ("it closes", at(21, "17:00"), False),
            ("a closed Sunday", at(27, "12:00"), False),
        ):
            with self.subTest(name):
                self.assertIs(window(now).is_open, expected)

    def test_a_schedule_that_never_opens_is_closed(self):
        for broken in (Schedule("", *STORE[1:]), Schedule("1", STORE.closes, STORE.opens)):
            with self.subTest(broken):
                self.assertIs(window(at(21, "20:00"), schedule=broken).is_open, False)


class LateRuleTests(SimpleTestCase):
    def test_an_order_is_late_when_its_promised_time_is_over(self):
        for now in (
            at(24, "03:10"),
            at(24, "08:07"),
            at(24, "11:59"),
            at(24, "17:00"),
            at(27, "13:20"),
            at(28, "09:41"),
        ):
            found = window(now)
            # Every 29 minutes of nine days, thirty seconds off so that none falls on an edge.
            created = at(18, "00:00") + datetime.timedelta(seconds=30)
            while created < now:
                with self.subTest(now=now, created=created):
                    over = found.promised_at(created) < now
                    self.assertEqual(found.is_late(paid(created)), over)
                created += datetime.timedelta(minutes=29)

    def test_only_a_paid_order_that_has_not_been_delivered_is_late(self):
        old = at(1, "09:00")
        late = {
            status: window(at(21, "12:00")).is_late(paid(old, status))
            for status in ("pending", "confirmed", "ready", "delivered", "cancelled")
        }

        self.assertEqual(
            [status for status, is_late in late.items() if is_late], ["confirmed", "ready"]
        )


class SameCountEverywhereTests(SalesTestCase):
    """Seven open orders, four of them late; one of the late ones waits for stock."""

    def setUp(self):
        super().setUp()
        never_closes(self)
        old = timezone.now() - datetime.timedelta(hours=6)
        for status in ("confirmed", "preparing", "ready"):
            make_order(status, f"Tarde {status}", created_at=old)
        second_lot_order(
            create_product("Arrachera", stock=Decimal("0"), track_stock=True), "0.750", hours_ago=9
        )
        for name in ("Uno", "Dos", "Tres"):
            make_order("confirmed", name)
        make_order("delivered", "Entregado", created_at=old)

    def page(self, name, **params):
        response = self.client.get(reverse(name), params)
        self.assertEqual(response.status_code, 200)
        return response

    def text(self, response):
        return " ".join(strip_tags(response.content.decode()).split())

    def test_the_home(self):
        now = self.page("panel:inicio").context["ahora"]

        self.assertEqual((now["open"], now["late"]), (7, 4))

    def test_the_board_counts_the_ones_that_wait_for_stock(self):
        context = self.page("orders:board").context
        said = {card["key"]: card["value"] for card in context["kpis"]}

        self.assertEqual((said["abiertos"], said["atrasados"]), ("7", "4"))
        self.assertEqual((context["open_count"], context["late_count"]), (7, 4))
        self.assertEqual(context["entregas"]["late_count"], 4)

    def test_the_order_that_waits_for_stock_says_it_is_late(self):
        html = self.page("orders:board").content.decode()
        row = re.search(r"<li[^>]*data-second-lot-row.*?</li>", html, re.S).group()

        self.assertIn("Atrasado", row)

    def test_productividad(self):
        self.assertEqual(self.page("panel:trabajadores").context["late_count"], 4)

    def test_the_greeting_and_the_suggestions_of_the_asistente(self):
        text = self.text(self.page("panel:asistente"))

        self.assertIn("Tienes 7 pedidos por entregar, 4 atrasados", text)
        self.assertIn("4 pedidos atrasados", text)

    def test_the_chat_names_the_late_ones_first_and_says_how_many_are_missing(self):
        response = self.client.post(
            reverse("panel:asistente_mensaje"), {"pregunta": "¿Cómo van los pedidos?"}
        )
        html = response.content.decode()
        listed = re.search(r'class="chat__filas".*?</ul>', html, re.S).group()
        rows = re.findall(r"<li( data-alerta)?>", listed)

        self.assertIn("Hay 7 pedidos abiertos y 4 van atrasados.", self.text(response))
        self.assertEqual([bool(row) for row in rows], [True, True, True, True, False])
        self.assertIn("y 2 más", self.text(response))

    def test_the_bell_counts_them_and_leads_to_the_board(self):
        html = self.page("panel:clientes").content.decode()
        bell = re.search(r"<div data-campana>.*?</ul>", html, re.S).group()

        self.assertIn(f'<a href="{reverse("orders:board")}">4 pedidos atrasados', bell)
        self.assertRegex(bell, r"data-campana-cuenta[^>]*>4<")
