"""The metrics the home of the panel hands to its template (ventas/views/tablero.py)."""

from django.urls import reverse

from ventas.tests.support import SalesTestCase
from ventas.tests.test_dashboard import KPIS


class LeastSoldTests(SalesTestCase):
    def test_the_least_sold_products_reach_the_home(self):
        least = [{"producto": "Chuleta ahumada", "ingreso": "40.00", "kg": "0.400"}]
        self.gateway.kpis = {**KPIS, "bottom5": least}

        response = self.client.get(reverse("panel:inicio"))

        self.assertEqual(response.context["metrics"]["bottom5"], least)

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


class NoVClassesTests(SalesTestCase):
    """GGA: the bars use the panel step partials, never generated `v-` classes."""

    def test_the_rendered_home_has_no_v_class_and_the_context_gives_plain_steps(self):
        import re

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
    is the panel's own `shop_settings.delivery_window_hours` (default 4 h), in minutes."""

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

        self.assertEqual(context["late_after_minutes"], 240)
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

        self.assertEqual(self.board()["late_after_minutes"], 120)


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

        self.assertEqual(self.board()["avg_stage_label"], "30\xa0minutos")

    def test_the_average_stage_time_uses_the_largest_unit_only(self):
        self.order("ready", in_stage=150)

        self.assertEqual(self.board()["avg_stage_label"], "2\xa0horas")

    def test_without_open_orders_there_is_no_average_and_the_counts_are_zero(self):
        self.order("delivered")

        context = self.board()

        self.assertIsNone(context["avg_stage_label"])
        self.assertEqual((context["open_count"], context["late_count"]), (0, 0))
