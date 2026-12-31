"""Asistente and Trabajadores answer with their own page, and the doors of the affiliate plan.

Lealtad and Agenda moved inside Clientes and Asistente: their old addresses stay as closed as they
were (where each one goes is in test_marco).
"""

from decimal import Decimal

from django.db import models
from django.test import TestCase
from django.urls import reverse

from panel.tests import sign_in_as_panel_admin

PAGES = {
    "panel:asistente": ("/panel/asistente/", "panel/asistente.html"),
    "panel:trabajadores": ("/panel/trabajadores/", "panel/trabajadores.html"),
}
MOVED = {
    "panel:lealtad": "/panel/lealtad/",
    "panel:agenda": "/panel/agenda/",
    "panel:productividad": "/panel/productividad/",
}


class NewSectionsTests(TestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)

    def test_each_section_renders_its_own_page(self):
        for name, (path, template) in PAGES.items():
            with self.subTest(name=name):
                self.assertEqual(reverse(name), path)
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, template)
                self.assertTemplateNotUsed(response, "panel/proximamente.html")

    def test_each_address_is_read_only_and_closed_to_customers(self):
        for path in (*(path for path, _ in PAGES.values()), *MOVED.values()):
            with self.subTest(path=path):
                self.assertEqual(self.client.post(path).status_code, 405)
                anonymous = self.client_class().get(path)
                self.assertRedirects(
                    anonymous, reverse("panel:acceso"), fetch_redirect_response=False
                )


class SectionContextTests(TestCase):
    """The real data panel-ui's templates draw instead of the example cards."""

    def setUp(self):
        from datetime import timedelta

        from django.utils import timezone

        from inventory.models import Category, Product
        from ventas.tests.support import never_closes
        from ventas.tests.test_dashboard import make_order

        sign_in_as_panel_admin(self.client)
        never_closes(self)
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

    def test_asistente_suggests_from_real_data_only(self):
        suggestions = self.context("panel:asistente")["suggestions"]

        kinds = {s["kind"] for s in suggestions}
        self.assertEqual(kinds, {"low_stock", "late", "slow_mover"})
        by_kind = {s["kind"]: s for s in suggestions}
        self.assertIn("Arrachera", by_kind["low_stock"]["title"])
        self.assertEqual(by_kind["late"]["url"], reverse("orders:board"))
        self.assertIn("Lengua", by_kind["slow_mover"]["text"])

    def test_the_late_suggestion_says_how_many_and_why(self):
        late = next(
            s for s in self.context("panel:asistente")["suggestions"] if s["kind"] == "late"
        )

        self.assertEqual(late["title"], "1 pedido atrasado")
        self.assertEqual(late["text"], "Ya pasó su hora de entrega.")


class LealtadContextTests(TestCase):
    """20261128000010: the program the panel reads, in panel-ui's shape (settings, tiers,
    customers, stats), and its four forms."""

    USER = "11111111-1111-1111-1111-111111111111"

    def setUp(self):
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

        self.assertRedirects(response, reverse("panel:clientes"), fetch_redirect_response=False)
        args = gateway.set_loyalty_settings.call_args.args
        self.assertEqual(args[:3], (Decimal("0.75"), Decimal("150"), True))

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
        self.assertEqual(save[:4], (None, "Oro", Decimal("10000"), Decimal("3")))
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
