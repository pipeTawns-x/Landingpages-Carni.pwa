"""Tests of «¿Qué cortes se venden más?» (/panel/ventas/grafica/): the sales chart of the panel.

One view answers two ways. An Ajax request gets JSON with the sales added up per cut, their totals
and the sales of each day; anything else gets the page, with the place of the React island that
draws the cards and the same numbers in a table that works with no script. The tests drive it with
the Django test client, signed in the way a real panel admin gets in (the handoff of a Supabase
token), and seed the `panel_orders` mirror the way the database would write it.
"""

import datetime
import json
import logging
import re
import uuid
from decimal import Decimal
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.core.serializers.json import DjangoJSONEncoder
from django.db import DatabaseError, models
from django.test import SimpleTestCase, TestCase
from django.urls import resolve, reverse
from django.utils import timezone
from django.utils.safestring import mark_safe

from inventory.models import Product
from panel.tests import hand_off, insert_profile, sign_in_as_panel_admin
from ventas import temporalidades
from ventas.models import PanelOrder
from ventas.tests.support import make_store, without_scene_script
from ventas.views.grafica import CHART_ENTRY, _change, sales_by_cut, sales_in

URL = "/panel/ventas/grafica/"
# What jQuery, axios and `fetch` callers add so the server knows the answer is wanted as data.
AJAX = {"X-Requested-With": "XMLHttpRequest"}
# A Sunday: the seven days of the chart are then the current week of the weekly chart of the home.
TODAY = datetime.date(2026, 12, 13)
# What the orders carry about a person. None of it may reach the chart.
CUSTOMER = {
    "name": "María López",
    "phone": "444 123 4567",
    "street": "Calle Falsa 123",
    "notes": "Tocar el timbre dos veces",
    "line_note": "para la señora Chela",
}
# What the JSON had before the cards: these five fields of a cut and these four of the answer keep
# their meaning, and the tests that pin them look only at them (`old_cuts`).
OLD_CUT_FIELDS = {"nombre", "kilos", "piezas", "ingresos_mxn", "pedidos"}
OLD_PAYLOAD_FIELDS = {"dias", "desde", "hasta", "cortes"}
# What the cards added, and nothing else: the id of the product (a name is not unique), the share
# of each cut, the totals of the window and the sales of each of its days. The board added the
# picture and the page of each cut, the window before this one and the channels.
CUT_FIELDS = OLD_CUT_FIELDS | {"id", "participacion", "foto", "url", "unidad"}
PAYLOAD_FIELDS = OLD_PAYLOAD_FIELDS | {"totales", "serie", "anterior", "cambio", "canales"}
# What the home added: how the store was used.
PAYLOAD_FIELDS |= {"compra_promedio_mxn", "horas", "entregas", "clientes", "reembolsos"}
# What the six timeframes added: which one it is, the bar that is still running and the way to the
# windows before and after (`ventas.temporalidades`, tests/test_temporalidades.py).
PAYLOAD_FIELDS |= {"por", "en_curso", "antes", "despues"}
SHARE_FIELDS = {"kilos", "piezas", "ingresos", "pedidos"}
TOTAL_FIELDS = {"kilos", "piezas", "ingresos_mxn", "pedidos"}
DAY_FIELDS = {"fecha", "hora"} | TOTAL_FIELDS


def local(day, hour=12, minute=0, second=0):
    """An aware datetime in the time zone of the store (America/Mexico_City)."""
    return timezone.make_aware(datetime.datetime.combine(day, datetime.time(hour, minute, second)))


def line(product, mode, kg, subtotal, pieces=None, note=None):
    """One line of `panel_orders.lines`, as the SQL view writes it: money and kilos as text."""
    return {
        "product_id": product.pk,
        "product_name": product.name,
        "sale_mode": mode,
        "quantity_kg": kg,
        "pieces": pieces,
        "unit_price": "0.00",
        "discount": "0.00",
        "subtotal": subtotal,
        "note": note,
    }


def seed_order(created_at, lines, total, status="confirmed", channel="mostrador"):
    """Write an order into the `panel_orders` mirror the way the database would."""
    row = PanelOrder(
        order_id=uuid.uuid4(),
        status=status,
        channel=channel,
        customer_name=CUSTOMER["name"],
        customer_phone=CUSTOMER["phone"],
        delivery_type="delivery",
        delivery_address={"calle": CUSTOMER["street"]},
        notes=CUSTOMER["notes"],
        payment_method="efectivo",
        currency="MXN",
        total_mxn=Decimal(total),
        created_at=created_at,
        updated_at=created_at,
        lines=lines,
    )
    # The mirror is read-only for Django: write it the way the database would.
    models.Model.save(row, force_insert=True)
    return row


class GuardTests(TestCase):
    """Who reaches the chart: a panel admin, and nobody else, on GET and HEAD only."""

    def test_the_route_is_the_one_of_the_contract(self):
        self.assertEqual(reverse("ventas:grafica"), URL)

    def test_the_route_carries_the_panel_guard(self):
        # `test_every_panel_route_is_guarded_unless_it_is_meant_to_be_public` reads this flag,
        # and a class-based view only has it if `method_decorator` put it on `dispatch`.
        self.assertTrue(getattr(resolve(URL).func, "panel_admin_required", False))

    def test_an_anonymous_visitor_is_sent_to_the_access_bridge_on_the_page_and_on_ajax(self):
        for headers in ({}, AJAX):
            with self.subTest(ajax=bool(headers)):
                response = self.client.get(URL, headers=headers)

                self.assertRedirects(
                    response, reverse("panel:acceso"), fetch_redirect_response=False
                )
                self.assertNotIn("application/json", response.get("Content-Type", ""))

    def test_a_signed_in_user_without_a_panel_role_is_sent_there_too(self):
        self.client.force_login(get_user_model().objects.create_user("a-customer"))

        for headers in ({}, AJAX):
            with self.subTest(ajax=bool(headers)):
                response = self.client.get(URL, headers=headers)

                self.assertRedirects(
                    response, reverse("panel:acceso"), fetch_redirect_response=False
                )

    def test_a_customer_of_the_store_cannot_open_a_panel_session_and_stays_out(self):
        customer_id = uuid.uuid4()
        insert_profile(customer_id, "customer")

        self.assertEqual(hand_off(self.client, customer_id).status_code, 403)
        for headers in ({}, AJAX):
            with self.subTest(ajax=bool(headers)):
                response = self.client.get(URL, headers=headers)

                self.assertRedirects(
                    response, reverse("panel:acceso"), fetch_redirect_response=False
                )

    def test_a_panel_admin_gets_in_on_get_and_head(self):
        sign_in_as_panel_admin(self.client)

        self.assertEqual(self.client.get(URL).status_code, 200)
        self.assertEqual(self.client.head(URL).status_code, 200)
        self.assertEqual(self.client.get(URL, headers=AJAX).status_code, 200)

    def test_every_other_method_is_refused_and_the_refusal_names_the_two_allowed(self):
        sign_in_as_panel_admin(self.client)

        for method in ("post", "put", "patch", "delete", "options"):
            with self.subTest(method=method):
                response = getattr(self.client, method)(URL)

                self.assertEqual(response.status_code, 405)
                self.assertEqual(response["Allow"], "GET, HEAD")

    def test_the_guard_runs_before_the_method_check(self):
        # A visitor with no panel session is sent to the bridge whatever the method, like the
        # sale at the counter: the 405 is for admins only, so it does not map the route for others.
        response = self.client.post(URL)

        self.assertRedirects(response, reverse("panel:acceso"), fetch_redirect_response=False)


class CutsCase(TestCase):
    """A panel admin signed in, a catalogue of three cuts and a month of orders around TODAY.

    The cuts are Bistec and Molida (sold by the kilo; Bistec also by the piece) and Camiseta (sold
    by the piece, so its lines carry no kilos). The orders, with the letter the tests use for
    them, are placed so that each one tests an edge of the rule it stands for.
    """

    @classmethod
    def setUpTestData(cls):
        cls.store = make_store()
        bistec, molida, camiseta = (cls.store[key] for key in ("bistec", "molida", "camiseta"))
        on = datetime.date
        cls.orders = {
            # Inside the seven days (Monday 7 to Sunday 13 December).
            "today": seed_order(
                local(TODAY),
                [
                    line(bistec, "weight", "2.500", "500.00"),
                    line(camiseta, "pieces", "0.000", "500.00", pieces=2),
                ],
                "1000.00",
            ),
            # Two lines of the same cut in one order: the order counts once for it.
            "midweek": seed_order(
                local(on(2026, 12, 10), 9),
                [
                    line(bistec, "weight", "1.500", "300.00"),
                    line(molida, "weight", "2.000", "280.00"),
                    line(molida, "money", "1.000", "140.00", note=CUSTOMER["line_note"]),
                ],
                "720.00",
                status="delivered",
            ),
            # A cut sold by the kilo and asked for in pieces: its kilos count, no pieces do.
            "by_pieces": seed_order(
                local(on(2026, 12, 8), 18),
                [line(bistec, "pieces", "0.300", "60.00", pieces=2)],
                "60.00",
                status="confirmed",
            ),
            "cancelled": seed_order(
                local(on(2026, 12, 9), 10),
                [line(bistec, "weight", "100.000", "20000.00")],
                "20000.00",
                status="cancelled",
            ),
            # 23:30 of the last day is already the next day in UTC: the day is the local one.
            "last_minute": seed_order(
                local(TODAY, 23, 30), [line(molida, "weight", "1.000", "140.00")], "140.00"
            ),
            # The very first instant of the first day is in.
            "first_instant": seed_order(
                local(on(2026, 12, 7), 0, 0, 0), [line(molida, "weight", "0.500", "70.00")], "70.00"
            ),
            # One second before the seven days: only the thirty days see it.
            "just_before": seed_order(
                local(on(2026, 12, 6), 23, 59, 59),
                [line(camiseta, "pieces", "0.000", "250.00", pieces=1)],
                "250.00",
            ),
            # One second before the thirty days, and the first instant of tomorrow: not seen.
            "too_old": seed_order(
                local(on(2026, 11, 13), 23, 59, 59),
                [line(molida, "weight", "50.000", "7000.00")],
                "7000.00",
            ),
            "tomorrow": seed_order(
                local(on(2026, 12, 14), 0, 0, 0),
                [line(molida, "weight", "20.000", "2800.00")],
                "2800.00",
            ),
        }

    def setUp(self):
        sign_in_as_panel_admin(self.client)
        # Pin the clock of the store's calendar: the window is counted back from this day.
        patcher = mock.patch("django.utils.timezone.localdate", return_value=TODAY)
        patcher.start()
        self.addCleanup(patcher.stop)

    def ajax(self, **params):
        """GET the chart as `fetch` does and return the response."""
        return self.client.get(URL, params, headers=AJAX)

    def payload(self, dias=None, **params):
        """The answer to an Ajax GET or, with `dias`, the sales of that many days as it writes them:
        the address offers the six timeframes, and the home and the assistant ask for any number."""
        if dias is not None:
            sales = sales_by_cut(TODAY, int(dias))
            return json.loads(json.dumps(sales, cls=DjangoJSONEncoder))
        response = self.ajax(**params)
        self.assertEqual(response.status_code, 200)
        return json.loads(response.content)

    def cuts(self, **params):
        """The cuts of the answer by name."""
        return {cut["nombre"]: cut for cut in self.payload(**params)["cortes"]}

    def old_cuts(self, **params):
        """The cuts as the answer had them before the cards: only their five first fields."""
        cuts = self.payload(**params)["cortes"]
        return [{field: cut[field] for field in OLD_CUT_FIELDS} for cut in cuts]


BISTEC_7 = {
    "nombre": "Bistec",
    "kilos": "4.300",
    "piezas": None,
    "ingresos_mxn": "860.00",
    "pedidos": 3,
}
MOLIDA = {
    "nombre": "Molida",
    "kilos": "4.500",
    "piezas": None,
    "ingresos_mxn": "630.00",
    "pedidos": 3,
}
CAMISETA_7 = {
    "nombre": "Camiseta",
    "kilos": None,
    "piezas": 2,
    "ingresos_mxn": "500.00",
    "pedidos": 1,
}
CAMISETA_30 = {
    "nombre": "Camiseta",
    "kilos": None,
    "piezas": 3,
    "ingresos_mxn": "750.00",
    "pedidos": 2,
}


class AjaxAnswerTests(CutsCase):
    """What an Ajax GET gets back: aggregates per cut, and nothing that names a person."""

    def test_an_ajax_request_gets_json(self):
        response = self.ajax()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")

    def test_the_answer_carries_the_window_the_cuts_their_totals_and_the_days_only(self):
        payload = self.payload()

        self.assertEqual(set(payload), PAYLOAD_FIELDS)
        self.assertEqual(
            (payload["dias"], payload["desde"], payload["hasta"]), (7, "2026-12-07", "2026-12-13")
        )
        for cut in payload["cortes"]:
            self.assertEqual(set(cut), CUT_FIELDS)
            self.assertEqual(set(cut["participacion"]), SHARE_FIELDS)
        self.assertEqual(set(payload["totales"]), TOTAL_FIELDS)
        for day in payload["serie"]:
            self.assertEqual(set(day), DAY_FIELDS)

    def test_the_old_fields_of_the_answer_mean_what_they_always_meant(self):
        # The cards only added fields: the window and the five fields of each cut, the ones the
        # table reads, are the numbers worked out by hand for the first version of the chart.
        payload = self.payload()

        self.assertEqual(
            {field: payload[field] for field in ("dias", "desde", "hasta")},
            {"dias": 7, "desde": "2026-12-07", "hasta": "2026-12-13"},
        )
        self.assertEqual(self.old_cuts(), [BISTEC_7, MOLIDA, CAMISETA_7])
        self.assertEqual(self.old_cuts(dias="30"), [BISTEC_7, CAMISETA_30, MOLIDA])

    def test_the_seven_days_add_up_to_the_numbers_worked_out_by_hand(self):
        self.assertEqual(self.old_cuts(), [BISTEC_7, MOLIDA, CAMISETA_7])

    def test_the_cuts_come_with_the_most_revenue_first(self):
        names = [cut["nombre"] for cut in self.payload()["cortes"]]

        self.assertEqual(names, ["Bistec", "Molida", "Camiseta"])

    def test_kilos_are_the_ones_of_products_sold_by_the_kilo_only(self):
        cuts = self.cuts()

        self.assertEqual(cuts["Bistec"]["kilos"], "4.300")
        self.assertEqual(cuts["Molida"]["kilos"], "4.500")
        self.assertIsNone(cuts["Camiseta"]["kilos"])

    def test_pieces_are_the_ones_of_products_sold_by_the_piece_only(self):
        cuts = self.cuts()

        self.assertEqual(cuts["Camiseta"]["piezas"], 2)
        # Bistec was also asked for in pieces (2 of them, 0.300 kg): it is a kilo cut, so those
        # pieces are kilos and not pieces.
        self.assertIsNone(cuts["Bistec"]["piezas"])
        self.assertIsNone(cuts["Molida"]["piezas"])

    def test_revenue_is_text_with_two_decimals_and_kilos_text_with_three(self):
        cuts = self.cuts()

        self.assertEqual(cuts["Bistec"]["ingresos_mxn"], "860.00")
        self.assertIsInstance(cuts["Bistec"]["ingresos_mxn"], str)
        self.assertIsInstance(cuts["Bistec"]["kilos"], str)
        self.assertIsInstance(cuts["Camiseta"]["pedidos"], int)

    def test_a_cancelled_order_counts_for_nothing(self):
        bistec = self.cuts()["Bistec"]

        # The cancelled order of the same week had 100 kg and $20,000.00 of Bistec in it.
        self.assertEqual(
            (bistec["kilos"], bistec["ingresos_mxn"], bistec["pedidos"]), ("4.300", "860.00", 3)
        )

    def test_an_order_counts_once_for_a_cut_even_with_two_lines_of_it(self):
        # The midweek order has two lines of Molida: both add up, and it is one order of Molida.
        self.assertEqual(self.cuts()["Molida"]["pedidos"], 3)  # midweek, last_minute, first_instant

    def test_the_first_instant_of_the_first_day_and_the_last_minute_of_the_last_are_in(self):
        molida = self.cuts()["Molida"]

        # 2.000 + 1.000 kg of the midweek order, plus 1.000 kg at 23:30 of the last day (already
        # tomorrow in UTC) and 0.500 kg at 00:00:00 of the first one. Miss either edge and it moves.
        self.assertEqual((molida["kilos"], molida["pedidos"]), ("4.500", 3))

    def test_the_second_before_the_window_and_the_first_instant_of_tomorrow_are_out(self):
        cuts = self.cuts()

        # The Camiseta of 23:59:59 on Dec 6 is the day before the first day; the 20 kg of Molida
        # at 00:00:00 on Dec 14 are tomorrow. The 50 kg of Nov 13 are out of the 30 days as well.
        self.assertEqual(cuts["Camiseta"]["piezas"], 2)
        self.assertEqual(cuts["Molida"]["ingresos_mxn"], "630.00")
        self.assertEqual(self.cuts(dias="30")["Molida"]["ingresos_mxn"], "630.00")

    def test_thirty_days_reach_back_to_the_first_instant_of_the_day_30_days_ago(self):
        payload = self.payload(dias="30")

        self.assertEqual(
            (payload["dias"], payload["desde"], payload["hasta"]), (30, "2026-11-14", "2026-12-13")
        )
        self.assertEqual(self.old_cuts(dias="30"), [BISTEC_7, CAMISETA_30, MOLIDA])

    def test_no_name_phone_address_note_or_order_id_leaves_the_server(self):
        body = self.ajax().content.decode()

        # Not vacuous: the cuts are in the body, so a leak would have had room to show.
        self.assertIn("Bistec", body)
        for order in self.orders.values():
            for needle in (str(order.pk), order.pk.hex):
                with self.subTest(order_id=needle):
                    self.assertNotIn(needle, body)
        for secret in CUSTOMER.values():
            with self.subTest(secret=secret):
                self.assertNotIn(secret, body)
        # How many customers there were is told, never who they are: three numbers.
        payload = json.loads(body)
        customers = payload.pop("clientes")
        self.assertEqual(set(customers), {"nuevos", "regresan", "sin_telefono"})
        self.assertEqual({type(count) for count in customers.values()}, {int})
        rest = json.dumps(payload).lower()
        for word in (
            "customer",
            "cliente",
            "phone",
            "tel",
            "address",
            "direcc",
            "order_id",
            "nota",
        ):
            with self.subTest(word=word):
                self.assertNotIn(word, rest)

    def test_a_window_with_no_sales_answers_an_empty_list_and_not_an_error(self):
        with mock.patch("django.utils.timezone.localdate", return_value=datetime.date(2030, 1, 1)):
            payload = self.payload()

        self.assertEqual(payload["cortes"], [])
        self.assertEqual((payload["dias"], payload["hasta"]), (7, "2030-01-01"))


def day_of(iso, kilos="0.000", piezas=0, ingresos="0.00", pedidos=0):
    """A row of `serie`: the sales of one local day. A day with no sales has only zeros."""
    return {
        "fecha": iso,
        "hora": None,
        "kilos": kilos,
        "piezas": piezas,
        "ingresos_mxn": ingresos,
        "pedidos": pedidos,
    }


# The seven days of CutsCase, worked out by hand from its orders (Monday 7 to Sunday 13):
# the first instant of Monday, the order of Tuesday, the cancelled one of Wednesday (it is
# in no day), the midweek order of Thursday, and on Sunday the order of noon and the one of 23:30.
SERIES_7 = [
    day_of("2026-12-07", kilos="0.500", ingresos="70.00", pedidos=1),
    day_of("2026-12-08", kilos="0.300", ingresos="60.00", pedidos=1),
    day_of("2026-12-09"),
    day_of("2026-12-10", kilos="4.500", ingresos="720.00", pedidos=1),
    day_of("2026-12-11"),
    day_of("2026-12-12"),
    day_of("2026-12-13", kilos="3.500", piezas=2, ingresos="1140.00", pedidos=2),
]
TOTALS_7 = {"kilos": "8.800", "piezas": 2, "ingresos_mxn": "1990.00", "pedidos": 5}
# The thirty days add the Camiseta of 23:59:59 of Saturday 6 December: 1 piece, $250.00, 1 order.
TOTALS_30 = {"kilos": "8.800", "piezas": 3, "ingresos_mxn": "2240.00", "pedidos": 6}
SHARES_7 = {
    "Bistec": {"kilos": "48.9", "piezas": None, "ingresos": "43.2", "pedidos": "60.0"},
    "Molida": {"kilos": "51.1", "piezas": None, "ingresos": "31.7", "pedidos": "60.0"},
    "Camiseta": {"kilos": None, "piezas": "100.0", "ingresos": "25.1", "pedidos": "20.0"},
}
SHARES_30 = {
    "Bistec": {"kilos": "48.9", "piezas": None, "ingresos": "38.4", "pedidos": "50.0"},
    "Molida": {"kilos": "51.1", "piezas": None, "ingresos": "28.1", "pedidos": "50.0"},
    "Camiseta": {"kilos": None, "piezas": "100.0", "ingresos": "33.5", "pedidos": "33.3"},
}


class TotalsTests(CutsCase):
    """The totals of the window: what the stat cards show, added up by the server."""

    def test_the_totals_are_the_numbers_worked_out_by_hand(self):
        self.assertEqual(self.payload()["totales"], TOTALS_7)
        self.assertEqual(self.payload(dias="30")["totales"], TOTALS_30)

    def test_money_and_kilos_are_text_with_the_decimals_of_the_cuts_and_orders_are_whole(self):
        totals = self.payload()["totales"]

        self.assertIsInstance(totals["ingresos_mxn"], str)
        self.assertIsInstance(totals["kilos"], str)
        self.assertIsInstance(totals["pedidos"], int)
        self.assertIsInstance(totals["piezas"], int)

    def test_an_order_with_two_cuts_counts_once_in_the_total_and_once_in_each_cut(self):
        payload = self.payload()

        # Bistec 3 + Molida 3 + Camiseta 1: the order of Sunday noon has Bistec and Camiseta, and
        # the midweek one has Bistec and Molida, so those two are counted twice by the cuts.
        self.assertEqual(sum(cut["pedidos"] for cut in payload["cortes"]), 7)
        self.assertEqual(payload["totales"]["pedidos"], 5)

    def test_the_totals_are_the_sum_of_the_cuts_and_of_the_days(self):
        payload = self.payload()
        totals = payload["totales"]
        cuts, days = payload["cortes"], payload["serie"]

        self.assertEqual(
            Decimal(totals["ingresos_mxn"]), sum(Decimal(cut["ingresos_mxn"]) for cut in cuts)
        )
        self.assertEqual(Decimal(totals["kilos"]), sum(Decimal(cut["kilos"] or 0) for cut in cuts))
        self.assertEqual(totals["piezas"], sum(cut["piezas"] or 0 for cut in cuts))
        self.assertEqual(
            Decimal(totals["ingresos_mxn"]), sum(Decimal(day["ingresos_mxn"]) for day in days)
        )
        self.assertEqual(Decimal(totals["kilos"]), sum(Decimal(day["kilos"]) for day in days))
        self.assertEqual(totals["pedidos"], sum(day["pedidos"] for day in days))

    def test_a_cancelled_order_is_in_no_total(self):
        # The cancelled order of the week had 100 kg and $20,000.00 in it.
        totals = self.payload()["totales"]

        self.assertEqual((totals["kilos"], totals["ingresos_mxn"]), ("8.800", "1990.00"))

    def test_a_line_of_a_product_that_is_gone_is_in_no_total_and_its_order_does_not_count(self):
        seed_order(
            local(TODAY, 10),
            [{"product_id": 987654, "quantity_kg": "5.000", "subtotal": "999.00", "pieces": None}],
            "999.00",
        )

        payload = self.payload()

        self.assertEqual(payload["totales"], TOTALS_7)
        self.assertEqual(payload["serie"], SERIES_7)

    def test_a_window_with_no_sales_has_totals_of_zero(self):
        with mock.patch("django.utils.timezone.localdate", return_value=datetime.date(2030, 1, 1)):
            payload = self.payload()

        empty = {"kilos": "0.000", "piezas": 0, "ingresos_mxn": "0.00", "pedidos": 0}
        self.assertEqual(payload["totales"], empty)


class SeriesTests(CutsCase):
    """The sales of each day of the window: what the sparklines of the cards draw."""

    def test_the_seven_days_have_a_row_each_with_the_numbers_worked_out_by_hand(self):
        self.assertEqual(self.payload()["serie"], SERIES_7)

    def test_the_thirty_days_have_thirty_rows_and_the_extra_sale_is_in_its_day(self):
        series = self.payload(dias="30")["serie"]

        self.assertEqual(len(series), 30)
        self.assertEqual((series[0]["fecha"], series[-1]["fecha"]), ("2026-11-14", "2026-12-13"))
        self.assertEqual(series[22], day_of("2026-12-06", piezas=1, ingresos="250.00", pedidos=1))
        self.assertEqual(series[-7:], SERIES_7)

    def test_a_day_without_sales_is_there_with_zeros(self):
        series = {day["fecha"]: day for day in self.payload()["serie"]}

        self.assertEqual(series["2026-12-11"], day_of("2026-12-11"))

    def test_the_day_of_an_order_is_the_local_one_and_not_the_utc_one(self):
        # 23:30 of Sunday in Mexico City is already Monday in UTC: it is Sunday's sale.
        series = {day["fecha"]: day for day in self.payload()["serie"]}

        self.assertEqual(series["2026-12-13"]["pedidos"], 2)
        self.assertNotIn("2026-12-14", series)

    def test_a_cancelled_order_is_in_no_day(self):
        series = {day["fecha"]: day for day in self.payload()["serie"]}

        self.assertEqual(series["2026-12-09"], day_of("2026-12-09"))

    def test_a_window_with_no_sales_still_has_a_row_of_zeros_for_each_day(self):
        with mock.patch("django.utils.timezone.localdate", return_value=datetime.date(2030, 1, 1)):
            series = self.payload()["serie"]

        self.assertEqual(len(series), 7)
        self.assertEqual(series[0], day_of("2029-12-26"))
        self.assertTrue(all(day == day_of(day["fecha"]) for day in series))


class ShareTests(CutsCase):
    """What part of the window each cut is: shown by a card when it is hovered or focused."""

    def test_each_cut_carries_the_id_of_its_product_because_a_name_is_not_unique(self):
        ids = {cut["nombre"]: cut["id"] for cut in self.payload()["cortes"]}

        self.assertEqual(
            ids,
            {
                "Bistec": self.store["bistec"].pk,
                "Molida": self.store["molida"].pk,
                "Camiseta": self.store["camiseta"].pk,
            },
        )

    def test_the_shares_of_the_seven_days_are_the_percentages_worked_out_by_hand(self):
        shares = {cut["nombre"]: cut["participacion"] for cut in self.payload()["cortes"]}

        self.assertEqual(shares, SHARES_7)

    def test_the_shares_of_the_thirty_days_are_the_percentages_worked_out_by_hand(self):
        shares = {cut["nombre"]: cut["participacion"] for cut in self.payload(dias="30")["cortes"]}

        self.assertEqual(shares, SHARES_30)

    def test_a_share_is_text_with_one_decimal(self):
        for cut in self.payload()["cortes"]:
            for measure, share in cut["participacion"].items():
                with self.subTest(cut=cut["nombre"], measure=measure):
                    if share is not None:
                        self.assertIsInstance(share, str)
                        self.assertRegex(share, r"^\d{1,3}\.\d$")

    def test_a_cut_has_no_share_of_the_measure_it_has_nothing_of(self):
        cuts = self.cuts()

        self.assertIsNone(cuts["Camiseta"]["participacion"]["kilos"])
        self.assertIsNone(cuts["Bistec"]["participacion"]["piezas"])

    def test_the_shares_of_the_income_add_up_to_a_hundred(self):
        shares = [Decimal(cut["participacion"]["ingresos"]) for cut in self.payload()["cortes"]]

        self.assertEqual(sum(shares), Decimal("100.0"))


class PreviousWindowTests(CutsCase):
    """The same number of days right before the window, and how much each measure moved."""

    def test_the_seven_days_before_are_the_numbers_worked_out_by_hand(self):
        self.assertEqual(
            self.payload()["anterior"],
            {
                "desde": "2026-11-30",
                "hasta": "2026-12-06",
                "kilos": "0.000",
                "piezas": 1,
                "ingresos_mxn": "250.00",
                "pedidos": 1,
            },
        )

    def test_the_change_is_a_whole_percentage_against_those_days(self):
        self.assertEqual(
            self.payload()["cambio"],
            # 1,990 against 250, 2 pieces against 1 and 5 orders against 1; no kilos before.
            {"kilos": None, "piezas": "100", "ingresos": "696", "pedidos": "400"},
        )

    def test_a_fall_is_negative_and_the_thirty_days_compare_with_the_thirty_before(self):
        payload = self.payload(dias=30)

        self.assertEqual(
            (payload["anterior"]["desde"], payload["anterior"]["hasta"]),
            ("2026-10-15", "2026-11-13"),
        )
        self.assertEqual(payload["anterior"]["ingresos_mxn"], "7000.00")
        self.assertEqual(
            payload["cambio"],
            {"kilos": "-82", "piezas": None, "ingresos": "-68", "pedidos": "500"},
        )

    def test_a_change_under_half_a_percent_is_zero_without_a_sign(self):
        self.assertEqual(_change(Decimal("99.8"), Decimal("100")), "0")

    def test_a_cancelled_order_of_those_days_counts_for_nothing(self):
        seed_order(
            local(datetime.date(2026, 12, 5)),
            [line(self.store["bistec"], "weight", "9.000", "1800.00")],
            "1800.00",
            status="cancelled",
        )

        self.assertEqual(self.payload()["anterior"]["ingresos_mxn"], "250.00")

    def test_what_was_sold_only_before_is_not_a_cut_of_the_window(self):
        # A week later the window holds one sale of Molida, and all the others are before it.
        payload = sales_by_cut(datetime.date(2026, 12, 20), 7)

        self.assertEqual([cut["nombre"] for cut in payload["cortes"]], ["Molida"])
        self.assertEqual(payload["anterior"]["ingresos_mxn"], "1990.00")

    def test_it_takes_four_queries_however_many_orders_there_are(self):
        with self.assertNumQueries(4):
            sales_by_cut(TODAY, 7)


class ChannelTests(CutsCase):
    """Where the sales came from: the store, the counter or WhatsApp."""

    def test_the_channels_come_with_the_most_revenue_first_and_their_share(self):
        seed_order(
            local(datetime.date(2026, 12, 11)),
            [line(self.store["bistec"], "weight", "1.200", "240.00")],
            "240.00",
            channel="web",
        )

        counter, web = self.payload()["canales"]

        self.assertEqual((counter["canal"], counter["nombre"]), ("mostrador", "Mostrador"))
        self.assertEqual((web["canal"], web["nombre"]), ("web", "Tienda en línea"))
        self.assertEqual(
            (web["ingresos_mxn"], web["kilos"], web["pedidos"]), ("240.00", "1.200", 1)
        )
        # 240 of 2,230 pesos, 1.2 of 10 kilos, none of the 2 pieces, 1 of 6 orders.
        self.assertEqual(
            web["participacion"],
            {"kilos": "12.0", "piezas": "0.0", "ingresos": "10.8", "pedidos": "16.7"},
        )

    def test_a_channel_the_shop_does_not_know_is_named_without_its_code(self):
        seed_order(
            local(TODAY),
            [line(self.store["bistec"], "weight", "1.000", "9000.00")],
            "9000.00",
            channel="x-9",
        )

        self.assertEqual(self.payload()["canales"][0]["nombre"], "Otro canal")

    def test_a_window_with_no_sales_has_no_channels(self):
        self.assertEqual(sales_by_cut(datetime.date(2027, 6, 1), 7)["canales"], [])


class CutPictureTests(CutsCase):
    """Each cut carries its picture, when it has one, and the page of the panel it leads to."""

    def test_the_picture_is_the_address_the_store_uses_and_empty_without_one(self):
        Product.objects.filter(pk=self.store["bistec"].pk).update(image_url="img/products/b.webp")
        Product.objects.filter(pk=self.store["molida"].pk).update(image_url="javascript:alert(1)")

        cuts = self.cuts()

        self.assertEqual(cuts["Bistec"]["foto"], "/img/products/b.webp")
        self.assertEqual(cuts["Molida"]["foto"], "")

    def test_the_unit_says_what_it_is_counted_in_and_a_package_is_not_a_piece(self):
        Product.objects.filter(pk=self.store["camiseta"].pk).update(price_unit="package")

        cuts = self.cuts()

        self.assertEqual((cuts["Bistec"]["unidad"], cuts["Camiseta"]["unidad"]), ("kg", "paquete"))
        self.assertContains(self.client.get(URL), "2 paquetes")

    def test_the_address_is_the_page_of_the_product(self):
        bistec = self.store["bistec"]

        self.assertEqual(self.cuts()["Bistec"]["url"], f"/panel/productos/{bistec.pk}/")


class FailureTests(CutsCase):
    """When the database fails the caller hears that, and nothing about why."""

    def test_a_database_failure_is_a_503_with_a_generic_message_on_ajax(self):
        boom = DatabaseError("password authentication failed for user django at 10.0.0.5")
        with (
            mock.patch("ventas.views.grafica.sales_in", side_effect=boom),
            self.assertLogs("ventas.grafica", level="ERROR"),
        ):
            response = self.ajax()

        self.assertEqual(response.status_code, 503)
        payload = json.loads(response.content)
        self.assertEqual(set(payload), {"error"})
        for leak in ("password", "django", "10.0.0.5", "DatabaseError"):
            self.assertNotIn(leak, response.content.decode())


def table_rows(html):
    """The cells of the data table as text: one list per row of its body."""
    body = re.search(r"<tbody[^>]*>(.*?)</tbody>", html, re.DOTALL).group(1)
    rows = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.DOTALL):
        cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.DOTALL)
        rows.append([re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", cell)).strip() for cell in cells])
    return rows


def table_foot(html):
    """The cells of the totals row of the data table, as text."""
    foot = re.search(r"<tfoot[^>]*>(.*?)</tfoot>", html, re.DOTALL).group(1)
    cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", foot, re.DOTALL)
    return [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", cell)).strip() for cell in cells]


class PageCase(CutsCase):
    """The orders of CutsCase, asked for as a page."""

    def setUp(self):
        super().setUp()
        # The Vite build has no entry for the chart until `npm run build:django` runs; the page
        # says so in the log, which these tests do not need to hear.
        logger = logging.getLogger("ventas.grafica")
        self.addCleanup(logger.setLevel, logger.level)
        logger.setLevel(logging.ERROR)

    def page(self, **params):
        response = self.client.get(URL, params)
        self.assertEqual(response.status_code, 200)
        return response, response.content.decode()


class PageTests(PageCase):
    """What a plain GET gets: the page in the frame of the panel, a canvas and the same table."""

    def test_a_plain_get_is_the_page_in_the_frame_of_the_panel(self):
        response, html = self.page()

        self.assertTemplateUsed(response, "ventas/grafica_ventas.html")
        self.assertTemplateUsed(response, "panel/base.html")
        self.assertIn("text/html", response["Content-Type"])
        self.assertIn(
            "<title>Ventas por corte · Panel · Carnicería El Señor de La Misericordia</title>", html
        )
        headings = re.findall(r"<h1[^>]*>(.*?)</h1>", html, re.DOTALL)
        # Short, like the link that opens it: the header of the panel cuts a long one on a phone.
        self.assertEqual([h.strip() for h in headings], ["Ventas por corte"])
        self.assertIn("¿Qué cortes se venden más?</h2>", html)

    def test_the_sale_leads_to_it_from_the_products_and_not_from_the_header(self):
        html = self.client.get(reverse("ventas:nueva")).content.decode()
        header = re.search(r"<header.*?</header>", html, re.DOTALL).group(0)
        products = html.split('id="productos-titulo"')[1]

        link = f'href="{reverse("ventas:grafica")}"'
        self.assertNotIn(link, header)
        self.assertIn(link, products)

    def test_it_leads_back_to_the_sale(self):
        _, html = self.page()

        self.assertIn(f'href="{reverse("ventas:nueva")}"', html)

    def test_it_has_no_canvas_and_leaves_an_empty_place_for_the_island_before_the_table(self):
        _, html = self.page()

        self.assertNotIn("<canvas", without_scene_script(html))
        places = re.findall(r"<div\b[^>]*data-grafica-isla[^>]*></div>", html)
        self.assertEqual(len(places), 1)
        before, after = html.split("data-grafica-respaldo")
        self.assertIn("data-grafica-isla", before)
        self.assertNotIn("<table", before)
        self.assertIn("<table", after)

    def test_the_table_is_what_the_page_shows_until_the_island_has_the_data(self):
        _, html = self.page()

        fallback = re.search(r"<div\b[^>]*data-grafica-respaldo[^>]*>", html).group(0)
        self.assertNotIn(" hidden", fallback)
        self.assertEqual(len(re.findall(r"<table", html)), 1)

    def test_the_table_holds_the_same_numbers_as_the_json(self):
        _, html = self.page()

        self.assertEqual(
            table_rows(html),
            [
                ["Bistec", "4.300 kg", "$860.00", "3"],
                ["Molida", "4.500 kg", "$630.00", "3"],
                ["Camiseta", "2 piezas", "$500.00", "1"],
            ],
        )

    def test_a_single_piece_is_singular(self):
        cap = Product.objects.create(
            category=self.store["merch"],
            name="Gorra",
            price_per_kg=Decimal("180.00"),
            price_unit="piece",
        )
        seed_order(local(TODAY, 10), [line(cap, "pieces", "0.000", "180.00", pieces=1)], "180.00")

        _, html = self.page()

        rows = {row[0]: row for row in table_rows(html)}
        self.assertEqual(rows["Gorra"], ["Gorra", "1 pieza", "$180.00", "1"])

    def test_money_and_kilos_over_a_thousand_are_grouped_and_kilos_keep_their_three_decimals(self):
        molida = self.store["molida"]
        seed_order(local(TODAY, 10), [line(molida, "weight", "999.000", "12345.60")], "12345.60")

        _, html = self.page()

        rows = {row[0]: row for row in table_rows(html)}
        self.assertEqual(rows["Molida"], ["Molida", "1,003.500 kg", "$12,975.60", "4"])

    def test_the_table_has_a_caption_and_headers_that_say_what_each_column_is(self):
        _, html = self.page()

        self.assertRegex(html, r"<caption[^>]*>[^<]*Ventas por corte[^<]*</caption>")
        columns = re.findall(r'<th scope="col"[^>]*>(.*?)</th>', html)
        self.assertEqual(columns, ["Corte", "Vendido", "Ingresos", "Pedidos"])
        # One header cell for the name in each row of the body (the <template> row is not counted).
        body = re.search(r"<tbody[^>]*>(.*?)</tbody>", html, re.DOTALL).group(1)
        self.assertEqual(len(re.findall(r'<th scope="row"', body)), 3)

    def test_the_page_names_its_window(self):
        _, html = self.page()

        self.assertRegex(html, r'<time[^>]*datetime="2026-12-07"[^>]*>07/12/2026</time>')
        self.assertRegex(html, r'<time[^>]*datetime="2026-12-13"[^>]*>13/12/2026</time>')

    def test_each_timeframe_is_a_page_and_its_link_is_the_marked_one(self):
        _, html = self.page(por="semana")

        self.assertIn("19/10/2026", html)
        self.assertEqual(
            table_rows(html),
            [
                ["Molida", "54.500 kg", "$7,630.00", "4"],
                ["Bistec", "4.300 kg", "$860.00", "3"],
                ["Camiseta", "3 piezas", "$750.00", "2"],
            ],
        )
        marked = re.findall(r'<a href="\?por=(\w+)" aria-current="true"', html)
        self.assertEqual(marked, ["semana"])

    def test_the_page_hands_the_island_what_it_shows_and_what_it_may_ask_for(self):
        def root(**params):
            _, html = self.page(**params)
            return re.search(r"<section[^>]*data-grafica-ventas[^>]*>", html).group(0)

        self.assertIn('data-endpoint="/panel/ventas/grafica/"', root())
        self.assertIn('data-por="mes"', root(por="mes"))
        self.assertIn('data-temporalidades="hora,dia,semana,mes,semestre,anio"', root())
        # A window of the past says where it ends; the one of today does not, so it stays today's.
        self.assertIn('data-hasta="2025-12-31"', root(por="mes", hasta="2025-12-10"))
        self.assertNotIn("data-hasta", root(por="mes"))

    def test_a_wrong_address_reaches_the_island_as_the_warning_to_show(self):
        def root(**params):
            _, html = self.page(**params)
            return re.search(r"<section[^>]*data-grafica-ventas[^>]*>", html).group(0)

        wrong = root(por="14")
        self.assertIn('data-aviso="Elige hora, día, semana, mes, 6 meses o año."', wrong)
        self.assertIn('data-por="dia"', wrong)
        self.assertNotIn("data-aviso", root(por="mes"))

    def test_it_says_what_the_revenue_leaves_out(self):
        response, _ = self.page()

        self.assertContains(response, "no está cancelado")
        self.assertContains(response, "envío")
        self.assertContains(response, "reembolsos")

    def test_a_window_with_no_sales_says_so_and_has_no_rows(self):
        with mock.patch("django.utils.timezone.localdate", return_value=datetime.date(2030, 1, 1)):
            response, html = self.page()

        self.assertContains(response, "Aún no hay ventas en este periodo.")
        self.assertEqual(table_rows(html), [])
        self.assertRegex(html, r"<div data-grafica-tabla[^>]* hidden")

    def test_the_note_about_the_revenue_is_not_inside_the_table_the_island_hides(self):
        _, html = self.page()

        # The island hides [data-grafica-respaldo] once it has the data; the note must outlive it.
        self.assertRegex(
            html,
            r"</table>\s*</div>\s*</div>\s*</div>\s*"
            r"<p[^>]*>Los ingresos suman los productos de cada pedido",
        )

    def test_the_page_has_no_control_that_does_nothing_without_script(self):
        _, html = self.page()

        self.assertNotRegex(html, r"<(?:fieldset|input|button)\b[^>]*data-grafica-")
        self.assertNotRegex(html, r"data-grafica-(?:medida|figura|lienzo|canvas)")

    def test_the_table_ends_with_the_totals_the_server_added_up(self):
        _, html = self.page()

        self.assertEqual(table_foot(html), ["Total", "8.800 kg y 2 piezas", "$1,990.00", "5"])
        _, html = self.page(por="semana")
        self.assertEqual(table_foot(html), ["Total", "58.800 kg y 3 piezas", "$9,240.00", "7"])

    def test_the_total_of_orders_counts_each_order_once_and_the_page_says_so(self):
        response, html = self.page()

        # The column adds up to 7 (two orders have two cuts) and the total says 5.
        self.assertEqual(sum(int(row[3]) for row in table_rows(html)), 7)
        self.assertEqual(table_foot(html)[3], "5")
        self.assertContains(response, "cada pedido una sola vez")

    def test_the_total_has_no_pieces_when_no_piece_was_sold(self):
        day = datetime.date(2030, 1, 1)
        molida = self.store["molida"]
        seed_order(local(day, 10), [line(molida, "weight", "2.000", "280.00")], "280.00")

        with mock.patch("django.utils.timezone.localdate", return_value=day):
            _, html = self.page()

        self.assertEqual(table_foot(html), ["Total", "2.000 kg", "$280.00", "1"])

    def test_a_database_failure_keeps_the_frame_and_shows_a_message_not_the_reason(self):
        boom = DatabaseError("connection to server at 10.0.0.5 refused")
        with (
            mock.patch("ventas.views.grafica.sales_in", side_effect=boom),
            self.assertLogs("ventas.grafica", level="ERROR"),
        ):
            response, html = self.page()

        self.assertTemplateUsed(response, "panel/base.html")
        self.assertContains(response, "No se pudieron cargar las ventas")
        self.assertNotIn("10.0.0.5", html)
        self.assertNotIn("<canvas", without_scene_script(html))
        self.assertEqual(re.findall(r"<table", html), [])

    def test_the_response_is_never_cached_and_varies_with_the_ajax_header(self):
        for headers in ({}, AJAX):
            with self.subTest(ajax=bool(headers)):
                response = self.client.get(URL, headers=headers)

                self.assertIn("no-store", response["Cache-Control"])
                self.assertIn("X-Requested-With", response["Vary"])


class ScriptTests(PageCase):
    """The chart script is a Vite entry of the site: no inline script, no CDN, and no page
    without its table when the build does not have the entry yet."""

    ENTRY = "src/entry/grafica-ventas.tsx"
    TAGS = mark_safe(
        '<link rel="modulepreload" href="/static/vite/assets/chart-1a2b3c.js">'
        '<script type="module" src="/static/vite/assets/grafica-4d5e6f.js"></script>'
    )

    def test_the_page_asks_vite_for_the_entry_and_loads_what_it_answers(self):
        with mock.patch("ventas.views.grafica.vite.vite_asset", return_value=self.TAGS) as asset:
            response, html = self.page()

        asset.assert_called_once_with(self.ENTRY)
        self.assertIn(self.TAGS, html)
        head = html.split("</head>")[0]
        self.assertIn(self.TAGS, head)

    def test_without_the_entry_in_the_build_the_page_still_serves_its_table(self):
        with mock.patch(
            "ventas.views.grafica.vite.vite_asset", side_effect=ImproperlyConfigured(self.ENTRY)
        ):
            response, html = self.page()

        self.assertEqual(len(table_rows(html)), 3)
        self.assertEqual(
            [tag for tag in re.findall(r"<script\b[^>]*>", html) if "grafica" in tag], []
        )

    def test_the_page_runs_no_inline_script_and_no_inline_style_and_loads_nothing_from_outside(
        self,
    ):
        with mock.patch("ventas.views.grafica.vite.vite_asset", return_value=self.TAGS):
            _, html = self.page()

        for tag in re.findall(r"<script\b[^>]*>", html):
            with self.subTest(tag=tag):
                self.assertRegex(tag, r'src="/static/')
        self.assertEqual(re.findall(r"<script\b[^>]*>\s*[^<\s]", html), [])
        self.assertNotIn("<style", html)
        self.assertNotRegex(html, r'\sstyle="')
        content = html.split("<main")[1].split("</main>")[0]
        self.assertNotRegex(content, r"https?://|//cdn")

    def test_the_content_security_policy_admits_scripts_from_the_site_only(self):
        response = self.client.get(URL)

        self.assertIn("script-src 'self'", response["Content-Security-Policy"])


class AggregationTests(CutsCase):
    """The sum itself: how many queries it takes and what it does with a line it cannot read."""

    def test_the_sum_takes_four_queries_however_many_orders_there_are(self):
        # The orders of both windows, their products, who had bought before and the refunds.
        with self.assertNumQueries(4):
            sales_by_cut(TODAY, 30)

    def test_a_line_that_is_not_a_line_is_skipped_and_the_chart_still_draws(self):
        molida = self.store["molida"]
        broken = [
            "not a line",
            {"product_id": molida.pk, "quantity_kg": "9.000", "subtotal": "n/a"},
            {"product_id": molida.pk, "quantity_kg": "9.000", "subtotal": "NaN"},
            {"product_id": molida.pk, "quantity_kg": "9.000"},
            {"quantity_kg": "9.000", "subtotal": "999.00"},
            {"product_id": "7", "quantity_kg": "9.000", "subtotal": "999.00"},
        ]
        seed_order(local(TODAY, 9), broken, "0.00")
        seed_order(local(TODAY, 9), "not even a list", "0.00")

        self.assertEqual(self.old_cuts(), [BISTEC_7, MOLIDA, CAMISETA_7])

    def test_a_line_with_unreadable_kilos_still_counts_its_money_and_its_order(self):
        molida = self.store["molida"]
        seed_order(
            local(TODAY, 9),
            [{"product_id": molida.pk, "quantity_kg": None, "pieces": None, "subtotal": "10.00"}],
            "10.00",
        )

        cut = self.cuts()["Molida"]

        self.assertEqual(
            (cut["kilos"], cut["ingresos_mxn"], cut["pedidos"]), ("4.500", "640.00", 4)
        )


class AgreementOfThePeriodsTests(CutsCase):
    """The same sales in days and in weeks: the periods have to agree on what was sold."""

    def last_week(self):
        """The last bar of the eight weeks: on the Sunday of these tests, Monday 7 to Sunday 13."""
        return sales_in(temporalidades.window("semana"))["serie"][-1]

    def test_the_last_of_the_eight_weeks_is_the_seven_days(self):
        week = self.last_week()

        self.assertEqual(week["fecha"], datetime.date(2026, 12, 7))
        # Five orders: today, midweek, by_pieces, last_minute (23:30 of Sunday) and first_instant
        # (00:00:00 of Monday). Neither period takes the cancelled one, the one at 23:59:59 of the
        # Sunday before, nor the one at 00:00:00 of the next Monday.
        self.assertEqual((week["ingresos_mxn"], week["pedidos"]), ("1990.00", 5))
        self.assertEqual({name: week[name] for name in TOTAL_FIELDS}, self.payload()["totales"])

    def test_they_still_agree_when_the_cancelled_order_is_not_cancelled(self):
        # The control of the test above: with the status changed both periods do move, and by the
        # same amount, so the agreement is not two zeros.
        self.orders["cancelled"].status = "delivered"
        models.Model.save(self.orders["cancelled"], update_fields=["status"])

        self.assertEqual(self.last_week()["ingresos_mxn"], "21990.00")
        self.assertEqual(self.payload()["totales"]["ingresos_mxn"], "21990.00")


class ViteEntryTests(SimpleTestCase):
    """What `npm run build:django` needs to find to build the chart script."""

    def test_the_entry_the_page_asks_for_exists_and_is_an_input_of_the_django_build(self):
        root = Path(settings.BASE_DIR).parent

        self.assertTrue((root / CHART_ENTRY).is_file(), f"{CHART_ENTRY} is missing")
        config = (root / "vite.django.config.js").read_text(encoding="utf-8")
        self.assertIn(CHART_ENTRY, config)

    def test_the_chart_is_a_react_island_with_no_charting_library_and_no_canvas(self):
        root = Path(settings.BASE_DIR).parent
        sources = [root / CHART_ENTRY, *sorted((root / "src" / "ventas").rglob("*.ts*"))]

        self.assertGreater(len(sources), 1, "src/ventas has no island")
        for path in sources:
            text = path.read_text(encoding="utf-8").lower()
            with self.subTest(path=str(path.relative_to(root))):
                self.assertNotIn("chart.js", text)
                self.assertNotIn("<canvas", text)
        for name in ("package.json", "vite.django.config.js"):
            with self.subTest(name=name):
                self.assertNotIn("chart.js", (root / name).read_text(encoding="utf-8").lower())

    def test_the_committed_build_has_the_entry_so_the_page_loads_the_island(self):
        manifest = Path(settings.BASE_DIR) / "static" / "vite" / ".vite" / "manifest.json"

        entry = json.loads(manifest.read_text(encoding="utf-8")).get(CHART_ENTRY)

        self.assertIsNotNone(entry, f"{CHART_ENTRY} is not in the committed Vite manifest")
        self.assertTrue(entry["isEntry"])
