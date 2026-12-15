"""Tests of «¿Qué cortes se venden más?» (/panel/ventas/grafica/): the sales chart of the panel.

One view answers two ways. An Ajax request gets JSON with the sales added up per cut; anything
else gets the page, with a <canvas> for the chart and the same numbers in a table. The tests drive
it with the Django test client, signed in the way a real panel admin gets in (the handoff of a
Supabase token), and seed the `panel_orders` mirror the way the database would write it.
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
from django.db import DatabaseError, models
from django.test import SimpleTestCase, TestCase
from django.urls import resolve, reverse
from django.utils import timezone
from django.utils.safestring import mark_safe

from inventory.models import Product
from panel import metrics
from panel.tests import hand_off, insert_profile, sign_in_as_panel_admin
from ventas.models import PanelOrder
from ventas.tests.support import make_store
from ventas.views.grafica import CHART_ENTRY, sales_by_cut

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
CUT_FIELDS = {"nombre", "kilos", "piezas", "ingresos_mxn", "pedidos"}
PAYLOAD_FIELDS = {"dias", "desde", "hasta", "cortes"}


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


def seed_order(created_at, lines, total, status="confirmed"):
    """Write an order into the `panel_orders` mirror the way the database would."""
    row = PanelOrder(
        order_id=uuid.uuid4(),
        status=status,
        channel="mostrador",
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
                status="pending",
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

    def payload(self, **params):
        response = self.ajax(**params)
        self.assertEqual(response.status_code, 200)
        return json.loads(response.content)

    def cuts(self, **params):
        """The cuts of the answer by name."""
        return {cut["nombre"]: cut for cut in self.payload(**params)["cortes"]}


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

    def test_the_answer_carries_the_window_and_the_cuts_and_nothing_else(self):
        payload = self.payload()

        self.assertEqual(set(payload), PAYLOAD_FIELDS)
        self.assertEqual(
            (payload["dias"], payload["desde"], payload["hasta"]), (7, "2026-12-07", "2026-12-13")
        )
        for cut in payload["cortes"]:
            self.assertEqual(set(cut), CUT_FIELDS)

    def test_the_seven_days_add_up_to_the_numbers_worked_out_by_hand(self):
        self.assertEqual(self.payload()["cortes"], [BISTEC_7, MOLIDA, CAMISETA_7])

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
        self.assertEqual(payload["cortes"], [BISTEC_7, CAMISETA_30, MOLIDA])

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
                self.assertNotIn(word, body.lower())

    def test_a_window_with_no_sales_answers_an_empty_list_and_not_an_error(self):
        with mock.patch("django.utils.timezone.localdate", return_value=datetime.date(2030, 1, 1)):
            payload = self.payload()

        self.assertEqual(payload["cortes"], [])
        self.assertEqual((payload["dias"], payload["hasta"]), (7, "2030-01-01"))


class PeriodTests(CutsCase):
    """The query `dias` is 7 or 30. Anything else is refused to a caller of the JSON."""

    def test_without_dias_the_seven_days_are_answered(self):
        self.assertEqual(self.payload()["dias"], 7)

    def test_dias_seven_and_thirty_are_the_two_periods(self):
        for days in (7, 30):
            with self.subTest(dias=days):
                self.assertEqual(self.payload(dias=str(days))["dias"], days)

    def test_any_other_dias_is_a_400_with_a_message_and_no_data(self):
        for raw in ("0", "1", "14", "31", "-7", "07", "7.0", " 7", "7 ", "abc", "", "7,30", "1e1"):
            with self.subTest(dias=raw):
                response = self.ajax(dias=raw)

                self.assertEqual(response.status_code, 400)
                self.assertEqual(response["Content-Type"], "application/json")
                self.assertEqual(
                    json.loads(response.content), {"error": "El periodo debe ser de 7 o 30 días."}
                )


class FailureTests(CutsCase):
    """When the database fails the caller hears that, and nothing about why."""

    def test_a_database_failure_is_a_503_with_a_generic_message_on_ajax(self):
        boom = DatabaseError("password authentication failed for user django at 10.0.0.5")
        with (
            mock.patch("ventas.views.grafica.sales_by_cut", side_effect=boom),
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
        header, content = html.split('id="productos-titulo"')

        link = f'href="{reverse("ventas:grafica")}"'
        self.assertNotIn(link, header)
        self.assertIn(link, content)

    def test_it_leads_back_to_the_sale(self):
        _, html = self.page()

        self.assertIn(f'href="{reverse("ventas:nueva")}"', html)

    def test_it_has_a_canvas_that_says_what_it_draws(self):
        _, html = self.page()

        canvases = re.findall(r"<canvas\b[^>]*>", html)
        self.assertEqual(len(canvases), 1)
        self.assertIn('role="img"', canvases[0])
        label = re.search(r'aria-label="([^"]+)"', canvases[0]).group(1)
        self.assertIn("barras horizontales", label)
        self.assertIn("últimos 7 días", label)
        self.assertIn("tabla", label)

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

    def test_the_two_periods_are_links_that_work_without_script(self):
        _, html = self.page()

        links = re.findall(r'<a href="\?dias=(\d+)"([^>]*)>(.*?)</a>', html)
        self.assertEqual(
            [(days, text) for days, _, text in links],
            [("7", "Últimos 7 días"), ("30", "Últimos 30 días")],
        )
        self.assertIn("aria-current", links[0][1])
        self.assertNotIn("aria-current", links[1][1])

    def test_thirty_days_is_the_page_of_the_thirty_days(self):
        _, html = self.page(dias="30")

        self.assertIn("14/11/2026", html)
        self.assertEqual(
            table_rows(html),
            [
                ["Bistec", "4.300 kg", "$860.00", "3"],
                ["Camiseta", "3 piezas", "$750.00", "2"],
                ["Molida", "4.500 kg", "$630.00", "3"],
            ],
        )
        links = re.findall(r'<a href="\?dias=(\d+)"([^>]*)>', html)
        self.assertNotIn("aria-current", links[0][1])
        self.assertIn("aria-current", links[1][1])

    def test_a_bad_dias_falls_back_to_seven_on_the_page_and_says_so(self):
        for raw in ("14", "abc", "", "7.0"):
            with self.subTest(dias=raw):
                response, html = self.page(dias=raw)

                self.assertContains(response, "El periodo debe ser de 7 o 30 días.")
                self.assertIn("07/12/2026", html)
                self.assertEqual(len(table_rows(html)), 3)

    def test_a_valid_dias_shows_no_warning(self):
        response, _ = self.page(dias="30")

        self.assertNotContains(response, "El periodo debe ser")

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

    def test_the_page_hands_its_script_the_address_and_the_period_in_data_attributes(self):
        _, html = self.page(dias="30")

        root = re.search(r"<section[^>]*data-grafica-ventas[^>]*>", html).group(0)
        self.assertIn('data-endpoint="/panel/ventas/grafica/"', root)
        self.assertIn('data-dias="30"', root)

    def test_the_controls_that_need_script_start_hidden(self):
        _, html = self.page()

        for hook in ("data-grafica-medida", "data-grafica-figura"):
            with self.subTest(hook=hook):
                self.assertRegex(html, rf"<[a-z]+[^>]*{hook}[^>]* hidden")

    def test_a_database_failure_keeps_the_frame_and_shows_a_message_not_the_reason(self):
        boom = DatabaseError("connection to server at 10.0.0.5 refused")
        with (
            mock.patch("ventas.views.grafica.sales_by_cut", side_effect=boom),
            self.assertLogs("ventas.grafica", level="ERROR"),
        ):
            response, html = self.page()

        self.assertTemplateUsed(response, "panel/base.html")
        self.assertContains(response, "No se pudieron cargar las ventas")
        self.assertNotIn("10.0.0.5", html)
        self.assertNotIn("<canvas", html)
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

    ENTRY = "src/entry/grafica-ventas.ts"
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

    def test_the_sum_takes_two_queries_however_many_orders_there_are(self):
        # One for the orders of the window, one for the products in them.
        with self.assertNumQueries(2):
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

        self.assertEqual(self.payload()["cortes"], [BISTEC_7, MOLIDA, CAMISETA_7])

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


class AgreementWithTheWeeklyChartTests(CutsCase):
    """The panel has two charts of sales. They have to agree on which orders are sales."""

    def revenue(self):
        return sum((Decimal(cut["ingresos_mxn"]) for cut in self.payload()["cortes"]), Decimal(0))

    def test_on_a_sunday_the_seven_days_are_the_current_week_of_the_weekly_chart(self):
        week = metrics.weekly_sales(TODAY)[-1]

        self.assertEqual(week["start"], datetime.date(2026, 12, 7))
        # Five orders: today, midweek, by_pieces, last_minute (23:30 of Sunday) and first_instant
        # (00:00:00 of Monday). Neither chart takes the cancelled one, the one at 23:59:59 of the
        # Sunday before, nor the one at 00:00:00 of the next Monday.
        self.assertEqual((week["total"], week["orders"]), (Decimal("1990.00"), 5))
        self.assertEqual(self.revenue(), week["total"])

    def test_a_cancelled_order_counts_in_neither_chart(self):
        cancelled = self.orders["cancelled"]
        week = metrics.weekly_sales(TODAY)[-1]

        self.assertEqual(
            (cancelled.status, cancelled.total_mxn), ("cancelled", Decimal("20000.00"))
        )
        self.assertLess(week["total"], cancelled.total_mxn)
        self.assertLess(self.revenue(), cancelled.total_mxn)

    def test_the_two_charts_still_agree_when_the_cancelled_order_is_not_cancelled(self):
        # The control of the test above: with the status changed, both charts do move, and by the
        # same amount, so the agreement is not two zeros.
        self.orders["cancelled"].status = "delivered"
        models.Model.save(self.orders["cancelled"], update_fields=["status"])

        week = metrics.weekly_sales(TODAY)[-1]

        self.assertEqual(week["total"], Decimal("21990.00"))
        self.assertEqual(self.revenue(), week["total"])


class ViteEntryTests(SimpleTestCase):
    """What `npm run build:django` needs to find to build the chart script."""

    def test_the_entry_the_page_asks_for_exists_and_is_an_input_of_the_django_build(self):
        root = Path(settings.BASE_DIR).parent

        self.assertTrue((root / CHART_ENTRY).is_file(), f"{CHART_ENTRY} is missing")
        config = (root / "vite.django.config.js").read_text(encoding="utf-8")
        self.assertIn(CHART_ENTRY, config)
