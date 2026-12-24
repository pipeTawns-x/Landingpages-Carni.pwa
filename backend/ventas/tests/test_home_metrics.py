"""The metrics the home of the panel hands to its template (ventas/views/tablero.py)."""

import datetime
import re
from pathlib import Path
from unittest import mock

from django.contrib.staticfiles import finders
from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError
from django.template import Context, Template
from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.safestring import mark_safe

from ventas.services import GatewayUnavailable
from ventas.tests.support import SalesTestCase, never_closes
from ventas.tests.test_activity import local, sale
from ventas.tests.test_dashboard import KPIS
from ventas.views.grafica import CHART_ENTRY, sales_by_cut
from ventas.views.tablero import SPARK, SPARK_WIDE


class LeastSoldTests(SalesTestCase):
    def test_the_least_sold_products_reach_the_home(self):
        least = [{"producto": "Chuleta ahumada", "ingreso": "40.00", "kg": "0.400"}]
        self.gateway.kpis = {**KPIS, "bottom5": least}

        response = self.client.get(reverse("panel:inicio"))

        self.assertEqual(response.context["metrics"]["bottom5"], [{**least[0], "has_kilos": True}])
        self.assertContains(response, "Chuleta ahumada")
        self.assertContains(response, "0.400 kg")

    def test_a_least_sold_package_shows_its_income_and_no_kilos(self):
        least = [{"producto": "Paquete Mini", "ingreso": "930.00", "kg": "0.000"}]
        self.gateway.kpis = {**KPIS, "bottom5": least}

        html = self.client.get(reverse("panel:inicio")).content.decode()

        card = html.split('aria-labelledby="menos-titulo"')[1].split("</section>")[0]
        self.assertIn("Paquete Mini", card)
        self.assertIn("$930.00", card)
        self.assertNotIn("kg", card)

    def test_without_least_sold_data_the_list_is_empty(self):
        self.gateway.kpis = KPIS

        response = self.client.get(reverse("panel:inicio"))

        self.assertEqual(response.context["metrics"]["bottom5"], [])


class TopProductsTests(SalesTestCase):
    def test_what_is_not_sold_by_weight_shows_no_kilos(self):
        self.gateway.kpis = {
            **KPIS,
            "top5": [
                {"producto": "Paquete Uno", "ingreso": "2450.00", "kg": "0.000"},
                {"producto": "Rib Eye", "ingreso": "230.00", "kg": "1.250"},
            ],
        }

        html = self.client.get(reverse("panel:inicio")).content.decode()

        self.assertIn("1.250 kg", html)
        self.assertNotIn("0.000 kg", html)


class TodayCardTests(SalesTestCase):
    """What was sold today, next to yesterday and a week ago, and the seven days in small bars."""

    def sell(self, days_ago, total):
        day = timezone.localdate() - datetime.timedelta(days=days_ago)
        sale(self.store["bistec"], local(day, 0), subtotal=total)

    def card(self):
        self.response = self.client.get(reverse("panel:inicio"))
        html = self.response.content.decode()
        return re.search(r'<section aria-labelledby="hoy-titulo".*?</section>', html, re.S).group(0)

    def test_it_names_yesterday_and_a_week_ago_and_turns_neither_into_a_percentage(self):
        for days_ago, total in ((0, "450.00"), (1, "210.00"), (6, "80.00"), (7, "1200.00")):
            self.sell(days_ago, total)

        card = self.card()

        self.assertEqual(self.response.context["hoy"]["total"], "450.00")
        self.assertIn("$450", card)
        self.assertRegex(card, r"Ayer</dt><dd[^>]*>\$210</dd>")
        self.assertRegex(card, r"Hace 7 días</dt><dd[^>]*>\$1,200</dd>")
        # The day has not ended: a percentage against a whole day would say that sales fell.
        self.assertNotIn("%", card)

    def test_it_is_the_last_bar_of_the_board(self):
        self.sell(0, "450.00")

        self.card()
        board = sales_by_cut(timezone.localdate(), 7)

        self.assertEqual(self.response.context["hoy"]["total"], board["serie"][-1]["ingresos_mxn"])

    def test_it_leads_to_the_sales_of_each_cut(self):
        self.assertIn(f'href="{reverse("ventas:grafica")}"', self.card())

    def test_the_small_bars_are_the_seven_days_scaled_to_the_best_one(self):
        self.sell(0, "450.00")
        self.sell(1, "210.00")

        card = self.card()

        bars = self.response.context["hoy"]["spark"]
        wide = self.response.context["hoy"]["spark_wide"]
        # The same week twice: beside the figure on a phone, below it where there is room.
        self.assertEqual(card.count("<rect"), 14)
        self.assertEqual(wide[-1]["height"], SPARK_WIDE["height"])
        self.assertAlmostEqual(wide[-2]["height"], SPARK_WIDE["height"] * 210 / 450, places=1)
        self.assertEqual(bars[-1]["height"], SPARK["height"])
        self.assertAlmostEqual(bars[-2]["height"], SPARK["height"] * 210 / 450, places=1)
        # Every bar stands on the same line, and a day without sales keeps a stub.
        self.assertEqual({round(bar["y"] + bar["height"], 1) for bar in bars}, {SPARK["height"]})
        self.assertEqual([bar["height"] for bar in bars[:5]], [SPARK["shortest"]] * 5)

    def test_a_week_without_sales_draws_only_stubs(self):
        self.card()

        bars = self.response.context["hoy"]["spark"]
        self.assertEqual({bar["height"] for bar in bars}, {SPARK["shortest"]})

    def test_when_the_sales_cannot_be_read_there_is_no_card_instead_of_a_zero(self):
        with mock.patch("ventas.views.grafica.sales_by_cut", side_effect=DatabaseError):
            response = self.client.get(reverse("panel:inicio"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Vendido hoy")
        self.assertContains(response, "No se pudo cargar el inventario")


class SalesBoardTests(SalesTestCase):
    """The board of the home: the island of the sales page over what the server already drew."""

    TAGS = mark_safe('<script type="module" src="/static/vite/assets/grafica-1a2b.js"></script>')

    def section(self):
        html = self.client.get(reverse("panel:inicio")).content.decode()
        return re.search(r"<section[^>]*data-grafica-ventas[^>]*>", html).group(0), html

    def test_it_tells_the_island_where_its_data_is_and_that_it_is_the_short_version(self):
        self.gateway.kpis = KPIS

        tag, html = self.section()

        self.assertIn(f'data-endpoint="{reverse("ventas:grafica")}"', tag)
        self.assertIn('data-modo="resumen"', tag)
        self.assertIn('data-por="dia"', tag)
        self.assertIn('data-temporalidades="hora,dia,semana,mes,semestre,anio"', tag)
        self.assertIn("<div data-grafica-isla></div>", html)

    def test_the_page_loads_the_bundle_of_the_island(self):
        self.gateway.kpis = KPIS

        with mock.patch("ventas.views.grafica.vite.vite_asset", return_value=self.TAGS) as asset:
            _, html = self.section()

        asset.assert_called_once_with(CHART_ENTRY)
        self.assertIn(self.TAGS, html.split("</head>")[0])

    def test_without_the_bundle_the_home_serves_what_the_server_drew(self):
        self.gateway.kpis = KPIS

        with mock.patch(
            "ventas.views.grafica.vite.vite_asset", side_effect=ImproperlyConfigured(CHART_ENTRY)
        ):
            _, html = self.section()

        self.assertIn(">Esta semana por día</h2>", html)
        self.assertNotIn("grafica-", html.split("</head>")[0])

    def test_while_the_data_arrives_there_is_the_shape_of_the_board_and_no_number(self):
        self.gateway.kpis = KPIS

        for url in (reverse("panel:inicio"), reverse("ventas:grafica")):
            with self.subTest(url=url):
                html = self.client.get(url).content.decode()

                wait = html.split("data-grafica-espera")[1].split("data-grafica-respaldo")[0]
                self.assertIn('aria-hidden="true" class="isla-espera', wait)
                self.assertNotRegex(wait, r"[$%]|kg|pedido")
                # Only one of the two is on sight, and the sheet decides which.
                self.assertRegex(html, r'data-grafica-respaldo[^>]*class="isla-respaldo ')

    def test_the_sheet_gives_three_seconds_to_the_island_and_then_shows_the_servers_version(self):
        css = Path(finders.find("panel/panel.css")).read_text(encoding="utf-8")

        self.assertRegex(css, r"\.isla-espera\{animation:[^}]*\b3s\b")
        self.assertRegex(css, r"@media \(scripting:none\)\{\.isla-espera\{display:none\}\}")
        self.assertRegex(
            css, r"@media \(scripting:enabled\)\{\.isla-respaldo\{animation:[^}]*\b3s\b"
        )
        self.assertIn(".isla-respaldo[data-a-la-vista]{animation:none}", css)

    def test_when_the_metrics_fail_the_board_is_still_offered(self):
        self.gateway.errors["panel_kpis"] = GatewayUnavailable()

        _, html = self.section()

        self.assertIn("<div data-grafica-isla></div>", html)
        self.assertNotIn("data-grafica-respaldo", html)


class WeekWithoutScriptTests(SalesTestCase):
    """The seven days the server draws for a visit without the island, with the island's colors."""

    def bars(self, series):
        self.gateway.kpis = {**KPIS, "serie_7d": series}
        html = self.client.get(reverse("panel:inicio")).content.decode()
        week = html.split('aria-labelledby="semana-titulo"')[1].split("</section>")[0]
        return week, re.findall(
            r'data-bar="height"[^>]*class="[^"]*?(bg-red|bg-sand|bg-chart-quiet)', week
        )

    def test_the_best_day_is_red_today_is_striped_and_the_rest_are_quiet(self):
        series = [{**day} for day in KPIS["serie_7d"]]
        series[2]["total"] = "900.00"

        week, colors = self.bars(series)

        quiet = "bg-chart-quiet"
        self.assertEqual(colors, [quiet, quiet, "bg-red", quiet, quiet, quiet, "bg-sand"])
        self.assertIn("rayado-claro bg-sand", week)

    def test_when_today_is_the_best_day_it_is_red(self):
        _, colors = self.bars(KPIS["serie_7d"])

        self.assertEqual(colors[-1], "bg-red")

    def test_a_week_without_sales_has_no_best_day(self):
        _, colors = self.bars([{**day, "total": "0.00"} for day in KPIS["serie_7d"]])

        self.assertNotIn("bg-red", colors)

    def test_the_amounts_are_written_with_their_thousands(self):
        series = [{**day} for day in KPIS["serie_7d"]]
        series[-1]["total"] = "3317.50"

        week, _ = self.bars(series)

        self.assertIn("$3,317.50", week)


class BigMoneyTests(SimpleTestCase):
    """`{% big_money %}`: the pesos lead, the cents are smaller, a reader hears it whole."""

    def render(self, amount):
        template = Template("{% load cifras %}{% big_money amount %}")
        return template.render(Context({"amount": amount}))

    def test_a_reader_gets_the_whole_amount_and_the_eye_gets_it_in_two_sizes(self):
        html = self.render("3317.50")

        self.assertIn('<span class="sr-only">$3,317.50</span>', html)
        self.assertRegex(html, r'aria-hidden="true">\$3,317<span class="text-\[0\.5em\][^>]*>\.50<')

    def test_what_is_not_a_number_leaves_a_dash_and_never_breaks_the_page(self):
        for amount in (None, "", "n/a"):
            with self.subTest(amount=amount):
                html = self.render(amount)

                self.assertIn('<span class="sr-only">—</span>', html)
                self.assertNotIn("$", html)


class NoVClassesTests(SalesTestCase):
    """GGA: the bars use the panel step partials, never generated `v-` classes."""

    def test_the_rendered_home_has_no_v_class_and_the_context_gives_plain_steps(self):
        self.gateway.kpis = KPIS

        response = self.client.get(reverse("panel:inicio"))

        html = response.content.decode()
        classes = " ".join(re.findall(r'class="([^"]*)"', html)).split()
        self.assertEqual([name for name in classes if name.startswith("v-")], [])
        metrics = response.context["metrics"]
        self.assertTrue(all(isinstance(day["bar_step"], int) for day in metrics["semana"]))
        self.assertTrue(all(isinstance(row["width_step"], int) for row in metrics["top5"]))
        self.assertNotIn("bar_class", metrics["semana"][0])


class LateOrdersTests(SalesTestCase):
    """The kanban alert: a paid order still open past the delivery window is late. The threshold
    is the panel's own `shop_settings.delivery_window_hours` (default 4 h)."""

    def setUp(self):
        super().setUp()
        never_closes(self)

    def board(self):
        return self.client.get(reverse("orders:board")).context

    def cards(self, context):
        return {o.customer_name: o for c in context["columns"] for o in c["orders"]}

    def test_an_open_order_older_than_the_window_is_late(self):
        from datetime import timedelta

        from django.utils import timezone

        from ventas.tests.test_dashboard import make_order

        old = timezone.now() - timedelta(hours=5)
        make_order("preparing", "Atrasado", created_at=old)
        make_order("confirmed", "A tiempo")
        make_order("delivered", "Entregado viejo", created_at=old)

        context = self.board()

        self.assertEqual(context["late_after_hours"], 4)
        cards = self.cards(context)
        self.assertTrue(cards["Atrasado"].is_late)
        self.assertFalse(cards["A tiempo"].is_late)
        self.assertFalse(cards["Entregado viejo"].is_late)

    def test_the_board_counts_its_late_orders(self):
        from datetime import timedelta

        from django.utils import timezone

        from ventas.tests.test_dashboard import make_order

        old = timezone.now() - timedelta(hours=5)
        make_order("preparing", "Atrasado 1", created_at=old)
        make_order("confirmed", "Atrasado 2", created_at=old)
        make_order("confirmed", "A tiempo")
        make_order("delivered", "Entregado viejo", created_at=old)

        self.assertEqual(self.board()["late_count"], 2)

    def test_an_empty_board_has_no_late_orders(self):
        self.assertEqual(self.board()["late_count"], 0)

    def test_the_threshold_follows_the_settings_of_the_panel(self):
        from ventas.models import ShopSettings

        ShopSettings.objects.create(delivery_window_hours=2)

        self.assertEqual(self.board()["late_after_hours"], 2)


class BoardSummaryTests(SalesTestCase):
    """The numbers the summary strip of the board shows: open, today, and the average stage time."""

    def board(self):
        return self.client.get(reverse("orders:board")).context

    def order(self, status, *, created=None, in_stage=None, name="Cliente"):
        from datetime import timedelta

        from django.db import models
        from django.utils import timezone

        from ventas.tests.test_dashboard import make_order

        now = timezone.now()
        row = make_order(status, name, created_at=created or now)
        if in_stage is not None:
            row.updated_at = now - timedelta(minutes=in_stage)
            models.Model.save(row, update_fields=["updated_at"])
        return row

    def test_open_orders_are_the_paid_ones_not_yet_delivered(self):
        for status in ("confirmed", "preparing", "ready", "delivered", "pending", "cancelled"):
            self.order(status)

        self.assertEqual(self.board()["open_count"], 3)

    def test_today_counts_the_orders_paid_since_midnight_in_mexico_city(self):
        from datetime import timedelta

        from django.utils import timezone

        midnight = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
        self.order("confirmed", created=midnight + timedelta(minutes=1))
        self.order("delivered", created=midnight + timedelta(minutes=2))
        self.order("preparing", created=midnight - timedelta(minutes=1))
        self.order("pending", created=midnight + timedelta(minutes=3))

        self.assertEqual(self.board()["today_count"], 2)

    def test_the_average_stage_time_of_the_open_orders_is_said_in_one_unit(self):
        self.order("preparing", in_stage=10)
        self.order("confirmed", in_stage=50)
        self.order("delivered", in_stage=5000)  # closed: it does not count

        self.assertEqual(self.board()["avg_stage_label"], "30\xa0min")

    def test_the_average_stage_time_uses_the_largest_unit_only(self):
        self.order("ready", in_stage=150)

        self.assertEqual(self.board()["avg_stage_label"], "2\xa0h")

    def test_without_open_orders_there_is_no_average_and_the_counts_are_zero(self):
        self.order("delivered")

        context = self.board()

        self.assertIsNone(context["avg_stage_label"])
        self.assertEqual((context["open_count"], context["late_count"]), (0, 0))
