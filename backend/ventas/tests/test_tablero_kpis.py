"""The four numbers of the board and their 7-day bars.

The four numbers keep the rules of `ventas/views/tablero.py` (Abiertos, Atrasados, Hoy and
Espera por paso). Each one also carries seven bars, one per local day of the store
(America/Mexico_City). The orders keep no status history, so a past day is rebuilt as a cohort:
the orders created that day, read as they stand now. Each definition is in the card's label.
"""

import datetime
from unittest import mock

from django.db import models
from django.urls import reverse

from ventas.tests.support import SalesTestCase
from ventas.tests.test_dashboard import make_order
from ventas.tests.test_tablero_isla import WithViteManifest

# 12:00 in Mexico City (UTC-6 in December), Thursday 10 December 2026.
NOW = datetime.datetime(2026, 12, 10, 18, 0, tzinfo=datetime.UTC)


def utc(day, hour, minute=0):
    return datetime.datetime(2026, 12, day, hour, minute, tzinfo=datetime.UTC)


class BoardKpiTests(WithViteManifest, SalesTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch("django.utils.timezone.now", return_value=NOW)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.url = reverse("orders:board")

    def kpis(self):
        response = self.client.get(self.url)
        return {card["key"]: card for card in response.context["kpis"]}, response

    def values(self, key):
        return [bar["value"] for bar in self.kpis()[0][key]["bars"]]

    def test_each_number_has_seven_bars_oldest_first_and_today_last(self):
        cards, _ = self.kpis()

        self.assertEqual(list(cards), ["abiertos", "atrasados", "hoy", "tiempo"])
        for card in cards.values():
            with self.subTest(card=card["key"]):
                days = [bar["day"] for bar in card["bars"]]
                self.assertEqual(len(days), 7)
                self.assertEqual(days[0], datetime.date(2026, 12, 4))
                self.assertEqual(days[-1], datetime.date(2026, 12, 10))
                self.assertTrue(card["bars"][-1]["is_today"])
                self.assertFalse(any(bar["is_today"] for bar in card["bars"][:-1]))

    def test_pedidos_hoy_counts_the_paid_orders_created_each_local_day(self):
        make_order("confirmed", created_at=utc(10, 15))
        make_order("preparing", created_at=utc(10, 7))
        make_order("delivered", created_at=utc(8, 20))
        make_order("pending", created_at=utc(10, 8))
        make_order("cancelled", created_at=utc(8, 20))

        self.assertEqual(self.values("hoy"), [0, 0, 0, 0, 1, 0, 2])

    def test_the_day_changes_at_midnight_of_mexico_city_not_of_utc(self):
        # 05:59 UTC is 23:59 of the 9th in Mexico City; 06:00 UTC is 00:00 of the 10th.
        make_order("confirmed", created_at=utc(10, 5, 59))
        make_order("confirmed", created_at=utc(10, 6, 0))

        self.assertEqual(self.values("hoy")[-2:], [1, 1])

    def test_abiertos_counts_the_orders_created_that_day_that_are_still_open(self):
        make_order("confirmed", created_at=utc(9, 15))
        make_order("ready", created_at=utc(9, 16))
        make_order("delivered", created_at=utc(9, 17))
        make_order("confirmed", created_at=utc(10, 15))

        self.assertEqual(self.values("abiertos")[-2:], [2, 1])

    def test_atrasados_counts_the_orders_of_that_day_that_are_late_now(self):
        make_order("confirmed", created_at=utc(9, 15))
        make_order("delivered", created_at=utc(9, 16))
        # Created two hours ago: inside the four-hour window, not late.
        make_order("confirmed", created_at=utc(10, 16))

        self.assertEqual(self.values("atrasados")[-2:], [1, 0])

    def test_tiempo_medio_is_the_average_minutes_in_stage_of_that_days_open_orders(self):
        first = make_order("preparing", created_at=utc(9, 15))
        second = make_order("preparing", created_at=utc(9, 16))
        make_order("delivered", created_at=utc(9, 17))
        for order, minutes in ((first, 30), (second, 90)):
            order.updated_at = NOW - datetime.timedelta(minutes=minutes)
            models.Model.save(order, update_fields=["updated_at"])

        bars = self.kpis()[0]["tiempo"]["bars"]

        self.assertEqual(bars[-2]["value"], 60)
        self.assertEqual(bars[-3]["value"], 0)

    def test_the_four_numbers_keep_their_rules(self):
        make_order("confirmed", created_at=utc(9, 15))
        make_order("preparing", created_at=utc(10, 16))
        make_order("delivered", created_at=utc(10, 17))
        make_order("pending", created_at=utc(10, 17))

        cards, response = self.kpis()

        self.assertEqual(response.context["open_count"], 2)
        self.assertEqual(response.context["late_count"], 1)
        self.assertEqual(response.context["today_count"], 2)
        self.assertEqual(cards["abiertos"]["value"], "2")
        self.assertEqual(cards["atrasados"]["value"], "1")
        self.assertEqual(cards["hoy"]["value"], "2")
        self.assertEqual(cards["tiempo"]["value"], response.context["avg_stage_label"])

    def test_bars_are_steps_from_zero_to_ten_of_the_best_day(self):
        make_order("confirmed", created_at=utc(10, 15))
        make_order("confirmed", created_at=utc(10, 16))
        make_order("confirmed", created_at=utc(9, 16))

        steps = [bar["step"] for bar in self.kpis()[0]["hoy"]["bars"]]

        self.assertEqual(steps[-2:], [5, 10])
        self.assertEqual(steps[0], 0)

    def test_the_wait_says_what_it_is_the_average_of(self):
        card = self.kpis()[0]["tiempo"]

        self.assertEqual((card["title"], card["short"]), ("Espera por paso", "Espera"))
        self.assertIn("Espera promedio", card["label"])

    def test_the_card_says_what_it_counts_in_its_accessible_label(self):
        make_order("confirmed", created_at=utc(10, 15))

        html = self.client.get(self.url).content.decode()

        self.assertIn("data-kpi-bars", html)
        self.assertIn("Últimos 7 días", html)
        self.assertIn("creados ese día que siguen abiertos", html)
        self.assertIn("siguen atrasados", html)

    def test_the_numbers_are_plain_text_and_only_the_bars_are_marked_to_animate(self):
        html = self.client.get(self.url).content.decode()

        self.assertNotIn("data-count-up", html)
        self.assertIn("data-kpi-bars", html)
