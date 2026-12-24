"""Tests of the six timeframes of the sales board: an hour, a day, a week, a month, half a year or a
year per bar (Eduardo, 2026-12-22: «como TradingView que se puede ver varias temporalidades»).

The windows are plain dates, so most of these tests need no database. The last ones ask the board
for them the way the page does.
"""

import datetime
import json
from decimal import Decimal
from unittest import mock

from django.db import models
from django.test import SimpleTestCase
from django.utils import timezone

from ventas import negocio, temporalidades
from ventas.models import StoreProfile
from ventas.tests.test_grafica import CutsCase, line, local, seed_order

day = datetime.date
# A Tuesday, in the second half of the year, at a quarter past one in the afternoon.
TODAY = day(2026, 12, 22)
NOW = local(TODAY, 13, 15)


def window(frame, until=None, now=NOW):
    with mock.patch("django.utils.timezone.now", return_value=now):
        return temporalidades.window(frame, until)


def days(moments):
    """The local days on which these moments fall, as ISO text."""
    return [timezone.localtime(moment).date().isoformat() for moment in moments]


class BarsTests(SimpleTestCase):
    """What each bar of each timeframe adds up."""

    def test_there_are_six_and_the_board_opens_by_the_day(self):
        self.assertEqual(
            temporalidades.FRAMES, ("hora", "dia", "semana", "mes", "semestre", "anio")
        )
        self.assertEqual(temporalidades.DEFAULT, "dia")

    def test_by_the_hour_it_is_one_whole_day(self):
        board = window("hora")

        self.assertEqual(len(board.starts), 24)
        self.assertEqual(
            (board.opens, board.closes), (local(TODAY, 0), local(day(2026, 12, 23), 0))
        )
        self.assertEqual(board.bar_of(local(TODAY, 13, 59, 59)), 13)
        self.assertEqual(board.bar_of(local(TODAY, 14)), 14)

    def test_by_the_day_it_is_seven_days(self):
        self.assertEqual(
            days(window("dia").starts), [f"2026-12-{number}" for number in range(16, 23)]
        )

    def test_by_the_week_it_is_eight_weeks_of_seven_whole_days(self):
        board = window("semana")

        self.assertEqual(len(board.starts), 8)
        self.assertEqual(days(board.starts)[-2:], ["2026-12-09", "2026-12-16"])
        self.assertEqual(days(board.starts)[0], "2026-10-28")

    def test_by_the_month_it_is_the_twelve_months_of_the_calendar(self):
        self.assertEqual(
            days(window("mes").starts), [f"2026-{number:02d}-01" for number in range(1, 13)]
        )

    def test_by_the_half_it_is_three_years(self):
        self.assertEqual(
            days(window("semestre").starts),
            ["2024-01-01", "2024-07-01", "2025-01-01", "2025-07-01", "2026-01-01", "2026-07-01"],
        )

    def test_by_the_year_it_is_five_years(self):
        self.assertEqual(
            days(window("anio").starts), [f"{number}-01-01" for number in range(2022, 2027)]
        )

    def test_none_of_them_goes_past_today(self):
        for frame in temporalidades.FRAMES:
            with self.subTest(frame=frame):
                board = window(frame)
                self.assertEqual(board.last_day, TODAY)
                self.assertTrue(board.running)


class AgainstTests(SimpleTestCase):
    """What the change of the cards is measured against."""

    def against(self, frame, until=None, now=NOW):
        opens, closes = window(frame, until, now).before
        return timezone.localtime(opens), timezone.localtime(closes)

    def test_today_is_compared_with_yesterday_up_to_the_same_hour(self):
        self.assertEqual(
            self.against("hora"), (local(day(2026, 12, 21), 0), local(day(2026, 12, 21), 13, 15))
        )

    def test_a_day_that_is_over_is_compared_with_the_whole_day_before(self):
        self.assertEqual(
            self.against("hora", day(2026, 12, 20)),
            (local(day(2026, 12, 19), 0), local(day(2026, 12, 20), 0)),
        )

    def test_days_and_weeks_are_compared_with_the_same_number_right_before(self):
        self.assertEqual(
            self.against("dia"), (local(day(2026, 12, 9), 0), local(day(2026, 12, 16), 0))
        )
        self.assertEqual(
            self.against("semana"), (local(day(2026, 9, 2), 0), local(day(2026, 10, 28), 0))
        )

    def test_the_months_are_compared_with_the_same_months_a_year_before(self):
        # Up to the same date: the last nine days of December are not here yet.
        self.assertEqual(
            self.against("mes"), (local(day(2025, 1, 1), 0), local(day(2025, 12, 23), 0))
        )

    def test_a_half_and_a_year_are_compared_one_with_the_one_before_up_to_the_same_date(self):
        self.assertEqual(
            self.against("semestre"), (local(day(2026, 1, 1), 0), local(day(2026, 6, 23), 0))
        )
        self.assertEqual(
            self.against("anio"), (local(day(2025, 1, 1), 0), local(day(2025, 12, 23), 0))
        )
        for frame in temporalidades.FRAMES:
            with self.subTest(frame=frame):
                self.assertEqual(window(frame).of_last_bar, frame in ("semestre", "anio"))

    def test_what_is_over_is_compared_whole(self):
        self.assertEqual(
            self.against("anio", day(2025, 3, 4)),
            (local(day(2024, 1, 1), 0), local(day(2025, 1, 1), 0)),
        )
        self.assertEqual(
            self.against("semestre", day(2025, 3, 4)),
            (local(day(2024, 7, 1), 0), local(day(2025, 1, 1), 0)),
        )
        self.assertEqual(
            self.against("mes", day(2025, 2, 10)),
            (local(day(2023, 3, 1), 0), local(day(2024, 3, 1), 0)),
        )

    def test_a_date_the_month_before_does_not_have_becomes_its_last_day(self):
        leap = local(day(2028, 2, 29), 10)
        self.assertEqual(self.against("anio", now=leap)[1], local(day(2027, 3, 1), 0))
        august = local(day(2026, 8, 31), 10)
        self.assertEqual(self.against("semestre", now=august)[1], local(day(2026, 3, 1), 0))


class WalkTests(SimpleTestCase):
    """The board goes back in time, one window at a time."""

    def test_a_past_day_brings_its_whole_bar(self):
        for frame, first, last in (
            ("hora", day(2025, 5, 14), day(2025, 5, 14)),
            ("dia", day(2025, 5, 8), day(2025, 5, 14)),
            ("semana", day(2025, 3, 20), day(2025, 5, 14)),
            ("mes", day(2024, 6, 1), day(2025, 5, 31)),
            ("semestre", day(2022, 7, 1), day(2025, 6, 30)),
            ("anio", day(2021, 1, 1), day(2025, 12, 31)),
        ):
            with self.subTest(frame=frame):
                board = window(frame, day(2025, 5, 14))
                self.assertEqual((board.first_day, board.last_day), (first, last))
                self.assertFalse(board.running)

    def test_a_step_back_and_a_step_forward_is_the_same_board(self):
        for frame in temporalidades.FRAMES:
            with self.subTest(frame=frame):
                now = window(frame)
                before = window(frame, now.earlier)
                self.assertEqual(before.closes, now.opens)
                self.assertEqual(window(frame, before.later(TODAY)), now)

    def test_there_is_nothing_after_today(self):
        for frame in temporalidades.FRAMES:
            with self.subTest(frame=frame):
                self.assertIsNone(window(frame).later(TODAY))
                self.assertEqual(window(frame, day(2030, 1, 1)), window(frame))


class BoardCase(CutsCase):
    """The board asked for as the page does, with the clock of the store at 13:15 of a Sunday."""

    def setUp(self):
        super().setUp()
        self.today = day(2026, 12, 13)
        patcher = mock.patch("django.utils.timezone.now", return_value=local(self.today, 13, 15))
        patcher.start()
        self.addCleanup(patcher.stop)

    def sell(self, moment, amount, kilos="1.000"):
        row = line(self.store["molida"], "weight", kilos, amount)
        return seed_order(moment, [row], amount)


class BoardTests(BoardCase):
    def test_every_timeframe_adds_up_the_same_in_its_bars_and_in_its_total(self):
        self.sell(local(day(2023, 4, 5)), "1000.00")
        for frame in temporalidades.FRAMES:
            with self.subTest(frame=frame):
                board = self.payload(por=frame)
                self.assertEqual(board["por"], frame)
                bars = sum(Decimal(bar["ingresos_mxn"]) for bar in board["serie"])
                self.assertEqual(f"{bars:.2f}", board["totales"]["ingresos_mxn"])
                self.assertGreater(bars, 0)

    def test_the_bars_of_a_year_have_what_was_sold_in_it(self):
        self.sell(local(day(2023, 12, 31), 23, 59), "1000.00")
        self.sell(local(day(2024, 1, 1), 0), "50.00")

        bars = {bar["fecha"][:4]: bar["ingresos_mxn"] for bar in self.payload(por="anio")["serie"]}

        self.assertEqual(list(bars), ["2022", "2023", "2024", "2025", "2026"])
        self.assertEqual((bars["2022"], bars["2023"], bars["2024"]), ("0.00", "1000.00", "50.00"))

    def test_the_change_of_a_year_is_this_year_against_the_last_up_to_the_same_date(self):
        year = Decimal(self.payload(por="anio")["serie"][-1]["ingresos_mxn"])
        self.sell(local(day(2025, 12, 13), 20), str(year / 2))
        self.sell(local(day(2025, 12, 14), 9), "99999.00")

        board = self.payload(por="anio")

        self.assertEqual(board["cambio"]["ingresos"], "100")
        self.assertEqual(
            (board["anterior"]["desde"], board["anterior"]["hasta"]), ("2025-01-01", "2025-12-13")
        )

    def test_the_change_of_today_leaves_out_what_yesterday_sold_later(self):
        self.sell(local(day(2026, 12, 12), 13), "570.00")
        self.sell(local(day(2026, 12, 12), 13, 16), "5000.00")

        board = self.payload(por="hora")

        # 1,000 at noon and 140 at 23:30, which the example has already written.
        self.assertEqual(board["totales"]["ingresos_mxn"], "1140.00")
        self.assertEqual(board["cambio"]["ingresos"], "100")

    def test_the_hours_go_from_opening_to_closing_and_further_when_something_was_sold(self):
        StoreProfile.objects.update_or_create(
            pk=1, defaults={**negocio.DEFAULTS, "opens": datetime.time(9)}
        )
        negocio.forget()
        self.addCleanup(negocio.forget)
        hours = [bar["hora"] for bar in self.payload(por="hora", hasta="2026-12-10")["serie"]]
        self.assertEqual(hours, list(range(9, 17)))

        self.sell(local(day(2026, 12, 10), 20, 5), "10.00")
        self.sell(local(day(2026, 12, 10), 7), "10.00")
        hours = [bar["hora"] for bar in self.payload(por="hora", hasta="2026-12-10")["serie"]]
        self.assertEqual(hours, list(range(7, 21)))

    def test_it_says_which_bar_is_still_running(self):
        board = self.payload(por="hora")
        self.assertEqual(board["serie"][board["en_curso"]]["hora"], 13)
        self.assertEqual(self.payload(por="dia")["en_curso"], 6)
        self.assertEqual(self.payload(por="anio")["en_curso"], 4)
        self.assertIsNone(self.payload(por="anio", hasta="2024-05-05")["en_curso"])

    def test_only_the_hours_carry_an_hour(self):
        for frame in temporalidades.FRAMES[1:]:
            with self.subTest(frame=frame):
                self.assertEqual({bar["hora"] for bar in self.payload(por=frame)["serie"]}, {None})

    def test_it_offers_to_go_back_only_while_there_are_sales_there(self):
        board = self.payload(por="dia")
        self.assertEqual((board["antes"], board["despues"]), ("2026-12-06", None))

        # The oldest sale of the example is of November 13.
        oldest = self.payload(por="dia", hasta="2026-11-15")
        self.assertEqual((oldest["antes"], oldest["despues"]), (None, "2026-11-22"))
        self.assertIsNone(self.payload(por="anio")["antes"])

    def test_a_cancelled_order_is_not_a_sale_to_go_back_to(self):
        gone = self.sell(local(day(2020, 1, 1)), "10.00")
        gone.status = "cancelled"
        models.Model.save(gone, update_fields=["status"])

        self.assertIsNone(self.payload(por="anio")["antes"])


class AddressTests(BoardCase):
    """`?por=` and `?hasta=`: what the address may ask for."""

    def test_without_them_it_is_the_last_seven_days(self):
        board = self.payload()
        self.assertEqual(
            (board["por"], board["desde"], board["hasta"]), ("dia", "2026-12-07", "2026-12-13")
        )

    def test_another_timeframe_is_refused(self):
        for raw in ("", "Mes", "mes ", "trimestre", "7", "años", "hora,dia"):
            with self.subTest(por=raw):
                response = self.ajax(por=raw)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(
                    json.loads(response.content),
                    {"error": "Elige hora, día, semana, mes, 6 meses o año."},
                )

    def test_a_day_that_is_not_a_day_is_refused(self):
        for raw in ("", "ayer", "2026-13-01", "2026-2-1", "20261201", "0001-01-01", "1999-12-31"):
            with self.subTest(hasta=raw):
                response = self.ajax(por="mes", hasta=raw)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(json.loads(response.content), {"error": "Esa fecha no existe."})

    def test_a_day_that_has_not_come_is_today(self):
        self.assertEqual(self.payload(por="mes", hasta="2999-01-01")["hasta"], "2026-12-13")

    def test_the_page_without_script_has_the_six_and_the_way_back(self):
        html = self.client.get("/panel/ventas/grafica/", {"por": "dia"}).content.decode()

        for frame, label in temporalidades.LABELS.items():
            with self.subTest(frame=frame):
                self.assertRegex(html, rf'<a href="\?por={frame}"[^>]*>{label}</a>')
        self.assertRegex(html, r'<a href="\?por=dia"[^>]*aria-current="true"')
        self.assertIn('href="?por=dia&amp;hasta=2026-12-06"', html)

    def test_a_wrong_address_opens_the_seven_days_and_says_so(self):
        for query in ({"por": "siglo"}, {"por": "mes", "hasta": "ayer"}):
            with self.subTest(query=query):
                response = self.client.get("/panel/ventas/grafica/", query)
                self.assertContains(response, "Se muestran los últimos 7 días.")
