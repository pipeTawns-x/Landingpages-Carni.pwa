"""The data of the retired Entregas page, which Inicio and the board still use: the open paid
orders by how they leave (`panel.entregas.open_groups`), the late count and the day summary."""

from datetime import timedelta

from django.db import models
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from panel import entregas as entregas_data
from panel.tests import sign_in_as_panel_admin
from ventas.models import ShopSettings
from ventas.tests.support import never_closes
from ventas.tests.test_dashboard import make_order


def order(status, name, delivery_type="pickup", hours_ago=0):
    row = make_order(status, name, created_at=timezone.now() - timedelta(hours=hours_ago))
    row.delivery_type = delivery_type
    models.Model.save(row)
    return row


class EntregasPageTests(TestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)
        never_closes(self)

    def context(self):
        home, pickup, late = entregas_data.open_groups()
        return {"domicilio": home, "recoger": pickup, "late_count": late}

    def names(self, rows):
        return [row.customer_name for row in rows]

    def test_it_splits_the_open_paid_orders_by_how_they_leave(self):
        order("confirmed", "A casa", "delivery")
        order("ready", "Recoge", "pickup")

        context = self.context()

        self.assertEqual(self.names(context["domicilio"]), ["A casa"])
        self.assertEqual(self.names(context["recoger"]), ["Recoge"])

    def test_only_paid_orders_that_are_not_delivered_are_listed(self):
        for status in ("confirmed", "preparing", "ready", "delivered", "pending", "cancelled"):
            order(status, f"En {status}", "delivery")

        listed = self.names(self.context()["domicilio"])

        self.assertCountEqual(listed, ["En confirmed", "En preparing", "En ready"])

    def test_the_oldest_order_comes_first(self):
        order("confirmed", "Nuevo", hours_ago=1)
        order("confirmed", "Viejo", hours_ago=3)

        self.assertEqual(self.names(self.context()["recoger"]), ["Viejo", "Nuevo"])

    def test_each_order_carries_its_labels_and_whether_it_is_late(self):
        order("preparing", "Atrasado", hours_ago=5)
        order("preparing", "A tiempo", hours_ago=1)

        rows = {row.customer_name: row for row in self.context()["recoger"]}

        self.assertTrue(rows["Atrasado"].is_late)
        self.assertFalse(rows["A tiempo"].is_late)
        self.assertEqual(rows["A tiempo"].status_label, "En preparación")


class EntregasLateCountTests(TestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)
        never_closes(self)

    def late_count(self):
        return self.client.get(reverse("orders:board")).context["entregas"]["late_count"]

    def test_it_counts_the_late_orders_of_both_lists_by_the_rule_of_the_board(self):
        order("preparing", "Atrasado a casa", "delivery", hours_ago=5)
        order("confirmed", "Atrasado recoge", "pickup", hours_ago=6)
        order("ready", "A tiempo", "pickup", hours_ago=1)

        self.assertEqual(self.late_count(), 2)

    def test_a_delivered_or_unpaid_old_order_is_not_late(self):
        order("delivered", "Entregado viejo", hours_ago=9)
        order("pending", "Sin pagar", hours_ago=9)

        self.assertEqual(self.late_count(), 0)

    def test_the_threshold_is_the_one_of_the_settings(self):
        order("confirmed", "Hace 3 horas", hours_ago=3)
        self.assertEqual(self.late_count(), 0)

        ShopSettings.objects.create(delivery_window_hours=2)

        self.assertEqual(self.late_count(), 1)


def stamped(
    status,
    name,
    delivery_type="pickup",
    created=None,
    delivered_after_min=None,
    lines=None,
    address=None,
    total="100.00",
):
    """An order written for a test; a delivered one gets its end `delivered_after_min` later."""
    created = created or timezone.now()
    row = make_order(status, name, total=total, created_at=created)
    row.delivery_type = delivery_type
    row.lines = lines or []
    row.delivery_address = address or {}
    if delivered_after_min is not None:
        row.updated_at = created + timedelta(minutes=delivered_after_min)
    models.Model.save(row)
    return row


class EntregasSummaryTests(TestCase):
    """Rule 2: the numbers of the day, from the orders that exist; nothing invented."""

    def setUp(self):
        sign_in_as_panel_admin(self.client)
        never_closes(self)

    def summary(self):
        return self.client.get(reverse("orders:board")).context["entregas"]["summary"]

    def tile(self, key):
        return {tile["key"]: tile for tile in self.summary()["tiles"]}[key]

    def test_it_counts_today_and_splits_home_from_pickup(self):
        stamped("confirmed", "A", "delivery")
        stamped("preparing", "B", "delivery")
        stamped("ready", "C", "pickup")
        stamped("pending", "Sin pagar", "pickup")
        stamped("cancelled", "Cancelado", "pickup")

        self.assertEqual(self.tile("hoy")["value"], "3")
        self.assertEqual(self.tile("domicilio")["value"], "2")
        self.assertEqual(self.tile("recoger")["value"], "1")

    def test_each_tile_carries_seven_daily_bars_oldest_first_ending_today(self):
        now = timezone.now()
        stamped("confirmed", "Hoy")
        stamped("confirmed", "Hoy 2")
        stamped("confirmed", "Ayer", created=now - timedelta(days=1))

        for tile in self.summary()["tiles"]:
            self.assertEqual(len(tile["bars"]), 7, tile["key"])
        counts = [bar["value"] for bar in self.tile("hoy")["bars"]]
        self.assertEqual(counts[-1], 2)
        self.assertEqual(counts[-2], 1)
        self.assertTrue(self.tile("hoy")["bars"][-1]["today"])

    def test_delivered_today_against_the_ones_still_pending(self):
        stamped("delivered", "Entregado", delivered_after_min=0)
        stamped("preparing", "En curso")

        tile = self.tile("entregados")

        self.assertEqual(tile["value"], "1")
        self.assertIn("1 pendiente", tile["detail"])

    def test_on_time_share_and_average_come_from_delivered_orders_only(self):
        past = timezone.now() - timedelta(hours=7)
        stamped("delivered", "Rapido", created=past, delivered_after_min=30)
        stamped("delivered", "Lento", created=past, delivered_after_min=330)
        stamped("preparing", "Abierto")

        tile = self.tile("a_tiempo")

        self.assertEqual(tile["value"], "50%")
        self.assertIn("180 min", tile["detail"])

    def test_with_no_delivered_orders_it_says_so_instead_of_inventing_a_number(self):
        stamped("preparing", "Abierto")

        tile = self.tile("a_tiempo")

        self.assertEqual(tile["value"], "—")
        self.assertIn("Aún sin entregas", tile["detail"])

    def test_hourly_chart_counts_the_paid_orders_of_the_week_by_hour_of_day(self):
        local = timezone.localtime().replace(hour=13, minute=10, second=0, microsecond=0)
        stamped("confirmed", "Una", created=local)
        stamped("confirmed", "Dos", created=local + timedelta(minutes=20))
        stamped("pending", "Sin pagar", created=local)
        stamped("confirmed", "Vieja", created=local - timedelta(days=9))

        hours = {item["hour"]: item["count"] for item in self.summary()["hours"]}

        self.assertEqual(hours[13], 2)
        self.assertEqual(sum(hours.values()), 2)
        self.assertEqual(self.summary()["peak"]["hour"], 13)

    def test_a_cancelled_or_unpaid_order_never_counts(self):
        stamped("cancelled", "X")
        stamped("pending", "Y")

        self.assertEqual(self.tile("hoy")["value"], "0")
        self.assertIsNone(self.summary()["peak"])


class EntregasCardTests(TestCase):
    """Rule 1: what each card carries, from the lines of the order."""

    def setUp(self):
        sign_in_as_panel_admin(self.client)
        never_closes(self)

    def rows(self, key):
        home, pickup, _late = entregas_data.open_groups()
        return {"domicilio": home, "recoger": pickup}[key]

    def test_it_summarises_the_items_and_the_initials(self):
        stamped(
            "confirmed",
            "Lucía Pérez",
            "delivery",
            lines=[
                {"product_name": "Arrachera", "quantity_kg": "1.500", "pieces": None},
                {"product_name": "Chorizo", "quantity_kg": None, "pieces": 2},
                {"product_name": "Costilla", "quantity_kg": "1.000", "pieces": None},
                {"product_name": "Pollo", "quantity_kg": "1.000", "pieces": None},
            ],
        )

        row = self.rows("domicilio")[0]

        self.assertEqual(row.initials, "LP")
        self.assertEqual(row.items_summary, "1.5 kg Arrachera, 2 pz Chorizo, 1 kg Costilla y 1 más")

    def test_an_order_without_lines_or_name_still_has_safe_values(self):
        stamped("confirmed", "", "pickup")

        row = self.rows("recoger")[0]

        self.assertEqual(row.items_summary, "")
        self.assertEqual(row.initials, "?")
