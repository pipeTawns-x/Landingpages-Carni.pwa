"""Entregas (/panel/entregas/): the paid orders that have not left the store, by how they leave."""

from datetime import timedelta

from django.db import models
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from panel.tests import sign_in_as_panel_admin
from ventas.models import ShopSettings
from ventas.tests.test_dashboard import make_order


def order(status, name, delivery_type="pickup", hours_ago=0):
    row = make_order(status, name, created_at=timezone.now() - timedelta(hours=hours_ago))
    row.delivery_type = delivery_type
    models.Model.save(row)
    return row


class EntregasPageTests(TestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)

    def context(self):
        return self.client.get(reverse("panel:entregas")).context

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

    def test_the_late_threshold_is_the_one_of_the_settings(self):
        self.assertEqual(self.context()["late_after_minutes"], 240)
        ShopSettings.objects.create(delivery_window_hours=2)

        self.assertEqual(self.context()["late_after_minutes"], 120)

    def test_the_page_draws_the_orders(self):
        order("confirmed", "Lucía Pérez", "delivery")

        response = self.client.get(reverse("panel:entregas"))

        self.assertTemplateUsed(response, "panel/entregas.html")
        self.assertContains(response, "Lucía Pérez")

    def test_a_customer_and_a_visitor_are_sent_to_the_access_bridge(self):
        from django.contrib.auth import get_user_model

        customer = Client()
        customer.force_login(get_user_model().objects.create_user("a-customer"))
        for client in (Client(), customer):
            response = client.get(reverse("panel:entregas"))

            self.assertRedirects(response, reverse("panel:acceso"), fetch_redirect_response=False)


class EntregasLateCountTests(TestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)

    def late_count(self):
        return self.client.get(reverse("panel:entregas")).context["late_count"]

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
