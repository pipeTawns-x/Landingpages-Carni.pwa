"""Lealtad, Asistente, Agenda and Productividad: guarded panel pages, never "en desarrollo"."""

from decimal import Decimal as Decimal_

from django.db import models
from django.test import TestCase
from django.urls import reverse

from panel.tests import sign_in_as_panel_admin

SECTIONS = {
    "panel:lealtad": ("/panel/lealtad/", "panel/lealtad.html"),
    "panel:asistente": ("/panel/asistente/", "panel/asistente.html"),
    "panel:agenda": ("/panel/agenda/", "panel/agenda.html"),
    "panel:productividad": ("/panel/productividad/", "panel/productividad.html"),
}


class NewSectionsTests(TestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)

    def test_each_section_renders_its_own_page(self):
        for name, (path, template) in SECTIONS.items():
            with self.subTest(name=name):
                self.assertEqual(reverse(name), path)
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, template)
                self.assertTemplateNotUsed(response, "panel/proximamente.html")

    def test_each_section_is_read_only_and_closed_to_customers(self):
        for name, (path, _) in SECTIONS.items():
            with self.subTest(name=name):
                self.assertEqual(self.client.post(path).status_code, 405)
                anonymous = self.client_class().get(path)
                self.assertRedirects(
                    anonymous, reverse("panel:acceso"), fetch_redirect_response=False
                )


class SectionContextTests(TestCase):
    """The real data panel-ui's templates draw instead of the example cards."""

    def setUp(self):
        from datetime import timedelta
        from decimal import Decimal

        from django.utils import timezone

        from inventory.models import Category, Product
        from ventas.tests.test_dashboard import make_order

        sign_in_as_panel_admin(self.client)
        meat = Category.objects.create(name="Res", slug="res")
        self.low = Product.objects.create(
            category=meat, name="Arrachera", price_per_kg=Decimal("400"), stock=Decimal("1")
        )
        self.idle = Product.objects.create(
            category=meat, name="Lengua", price_per_kg=Decimal("300"), stock=Decimal("20")
        )
        old = timezone.now() - timedelta(days=2)  # late, and not on today's agenda
        self.late = make_order("preparing", "Atrasada", created_at=old)
        self.today = make_order("ready", "Hoy", channel="web")
        self.done = make_order("delivered", "Entregada")
        make_order("pending", "Sin pagar")

    def context(self, name):
        return self.client.get(reverse(name)).context

    def test_productividad_counts_the_paid_orders_by_status_and_the_late_ones(self):
        data = self.context("panel:productividad")["productivity"]

        self.assertEqual(data["late_after_minutes"], 240)
        self.assertEqual(data["late_count"], 1)
        self.assertEqual(data["delivered_today"], 1)
        self.assertEqual(
            [(row["status"], row["count"]) for row in data["by_status"]],
            [
                ("confirmed", 0),
                ("preparing", 1),
                ("ready", 1),
                ("out_for_delivery", 0),
                ("delivered", 1),
            ],
        )
        self.assertIsNone(data["avg_paid_to_ready_min"])

    def test_agenda_lists_todays_paid_orders_not_yet_delivered(self):
        rows = self.context("panel:agenda")["agenda_today"]

        self.assertEqual([row["label"] for row in rows], ["Hoy"])
        self.assertEqual(
            rows[0]["order_url"], reverse("ventas:pedido_detalle", args=[self.today.pk])
        )
        self.assertEqual(rows[0]["kind"], "pickup")

    def test_asistente_suggests_from_real_data_only(self):
        suggestions = self.context("panel:asistente")["suggestions"]

        kinds = {s["kind"] for s in suggestions}
        self.assertEqual(kinds, {"low_stock", "late", "slow_mover"})
        by_kind = {s["kind"]: s for s in suggestions}
        self.assertIn("Arrachera", by_kind["low_stock"]["title"])
        self.assertEqual(by_kind["late"]["url"], reverse("orders:board"))
        self.assertIn("Lengua", by_kind["slow_mover"]["text"])

    def test_the_late_suggestion_words_the_threshold_like_the_board(self):
        late = next(
            s for s in self.context("panel:asistente")["suggestions"] if s["kind"] == "late"
        )

        self.assertIn("más de 4 h", late["text"])
        self.assertNotIn("240", late["text"])

    def test_a_threshold_that_is_not_whole_hours_is_in_minutes(self):
        from panel.views_secciones import threshold_words

        self.assertEqual(threshold_words(240), "más de 4 h")
        self.assertEqual(threshold_words(90), "más de 90 min")

    def test_lealtad_has_no_data_yet(self):
        self.assertNotIn("loyalty", self.context("panel:lealtad"))


class PaidToReadyTests(TestCase):
    """20261128000009: orders.ready_at; the average from paid (born paid) to ready, in minutes."""

    def test_the_average_comes_from_ready_at(self):
        from datetime import timedelta

        from django.utils import timezone

        from ventas.models import PanelOrder
        from ventas.tests.test_dashboard import make_order

        sign_in_as_panel_admin(self.client)
        paid = timezone.now() - timedelta(hours=2)
        for minutes, status in ((30, "ready"), (50, "delivered")):
            order = make_order(status, f"Listo en {minutes}", created_at=paid)
            row = PanelOrder.objects.get(pk=order.pk)
            row.ready_at = paid + timedelta(minutes=minutes)
            models.Model.save(row, update_fields=["ready_at"])
        make_order("preparing", "Aún no", created_at=paid)

        data = self.client.get(reverse("panel:productividad")).context["productivity"]

        self.assertEqual(data["avg_paid_to_ready_min"], 40)


class LealtadContextTests(TestCase):
    """20261128000010: the program the panel reads, in panel-ui's shape (settings, tiers,
    customers, stats), and its four forms."""

    USER = "11111111-1111-1111-1111-111111111111"

    def setUp(self):
        from decimal import Decimal

        from ventas.models import LoyaltyCustomer, LoyaltySettings, LoyaltyTier

        sign_in_as_panel_admin(self.client)
        models.Model.save(
            LoyaltySettings(
                point_value_mxn=Decimal("0.50"), min_order_mxn=Decimal("100"), is_active=True
            ),
            force_insert=True,
        )
        for pk, name, spend, pct in ((1, "Plata", "5000", "2"), (2, "Bronce", "0", "1")):
            models.Model.save(
                LoyaltyTier(id=pk, name=name, min_spend_mxn=Decimal(spend), earn_pct=Decimal(pct)),
                force_insert=True,
            )
        models.Model.save(
            LoyaltyCustomer(
                user_id=self.USER,
                full_name="Ana",
                points=120,
                lifetime_spend_mxn=Decimal("800"),
                tier_name="Bronce",
                earn_pct=Decimal("1"),
            ),
            force_insert=True,
        )

    def test_the_program_reaches_the_page(self):
        from decimal import Decimal

        loyalty = self.client.get(reverse("panel:lealtad")).context["loyalty"]

        self.assertEqual(
            loyalty["settings"],
            {
                "point_value_mxn": Decimal("0.50"),
                "min_order_mxn": Decimal("100"),
                "is_active": True,
            },
        )
        self.assertEqual([t["name"] for t in loyalty["tiers"]], ["Bronce", "Plata"])
        self.assertEqual(set(loyalty["tiers"][0]), {"id", "name", "min_spend_mxn", "earn_pct"})
        self.assertEqual(loyalty["customers"][0]["full_name"], "Ana")
        self.assertEqual(loyalty["stats"], {"customers": 1, "points_total": 120})

    def post(self, name, data):
        return self.client.post(reverse(name), data)

    def test_the_settings_form_goes_through_its_door(self):
        from unittest import mock

        gateway = mock.Mock()
        with mock.patch("ventas.services.get_gateway", return_value=gateway):
            response = self.post(
                "panel:lealtad_ajustes",
                {"point_value_mxn": "0.75", "min_order_mxn": "150", "is_active": "1"},
            )

        self.assertRedirects(response, reverse("panel:lealtad"), fetch_redirect_response=False)
        args = gateway.set_loyalty_settings.call_args.args
        self.assertEqual(args[:3], (Decimal_("0.75"), Decimal_("150"), True))

    def test_a_tier_is_saved_and_deleted_through_their_doors(self):
        from unittest import mock

        gateway = mock.Mock()
        with mock.patch("ventas.services.get_gateway", return_value=gateway):
            self.post(
                "panel:lealtad_nivel",
                {"id": "", "name": "Oro", "min_spend_mxn": "10000", "earn_pct": "3"},
            )
            self.post("panel:lealtad_nivel_borrar", {"id": "1"})

        save = gateway.save_loyalty_tier.call_args.args
        self.assertEqual(save[:4], (None, "Oro", Decimal_("10000"), Decimal_("3")))
        self.assertEqual(gateway.delete_loyalty_tier.call_args.args[0], 1)

    def test_a_points_adjustment_needs_its_note(self):
        from unittest import mock

        gateway = mock.Mock()
        with mock.patch("ventas.services.get_gateway", return_value=gateway):
            self.post("panel:lealtad_puntos", {"user_id": self.USER, "points": "-20", "note": " "})
            self.post(
                "panel:lealtad_puntos", {"user_id": self.USER, "points": "-20", "note": "Canje"}
            )

        self.assertEqual(gateway.adjust_loyalty_points.call_count, 1)
        self.assertEqual(gateway.adjust_loyalty_points.call_args.args[1:3], (-20, "Canje"))

    def test_customers_cannot_post_the_forms(self):
        anonymous = self.client_class()
        for name in (
            "panel:lealtad_ajustes",
            "panel:lealtad_nivel",
            "panel:lealtad_nivel_borrar",
            "panel:lealtad_puntos",
        ):
            with self.subTest(name=name):
                self.assertEqual(anonymous.post(reverse(name), {}).status_code, 302)
