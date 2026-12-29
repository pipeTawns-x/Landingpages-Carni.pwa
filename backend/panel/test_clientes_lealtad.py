"""The forms of the affiliate plan of Clientes: its rules, its levels and the points of a customer.

Each one goes through its `panel:lealtad_*` door and comes back to Clientes. The page itself is in
test_clientes_plan.
"""

from decimal import Decimal
from unittest import mock

from django.contrib.messages import get_messages
from django.db import models
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from panel.tests import sign_in_as_panel_admin
from ventas.models import LoyaltyCustomer, LoyaltyMovement, LoyaltySettings, LoyaltyTier

ANA = "11111111-1111-1111-1111-111111111111"


def save(obj):
    models.Model.save(obj, force_insert=True)  # a test double of the database, the only writer


def seed_program():
    save(
        LoyaltySettings(
            point_value_mxn=Decimal("0.50"), min_order_mxn=Decimal("100"), is_active=True
        )
    )
    for pk, name, spend, pct in (
        (1, "Bronce", "0", "1"),
        (2, "Plata", "5000", "2"),
        (3, "Oro", "10000", "3"),
    ):
        save(LoyaltyTier(id=pk, name=name, min_spend_mxn=Decimal(spend), earn_pct=Decimal(pct)))
    save(
        LoyaltyCustomer(
            user_id=ANA,
            full_name="Ana",
            points=120,
            lifetime_spend_mxn=Decimal("800"),
            tier_name="Bronce",
            earn_pct=Decimal("1"),
        )
    )
    save(
        LoyaltyMovement(
            id=1,
            user_id=ANA,
            points=120,
            reason="earn",
            note="Compra de abril",
            created_at=timezone.now(),
        )
    )


class SettingsTests(TestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)
        seed_program()

    def test_saving_the_settings_goes_through_the_door_and_comes_back(self):
        gateway = mock.Mock()
        with mock.patch("ventas.services.get_gateway", return_value=gateway):
            response = self.client.post(
                reverse("panel:lealtad_ajustes"),
                {"point_value_mxn": "0.75", "min_order_mxn": "150", "is_active": "1"},
            )

        self.assertRedirects(response, reverse("panel:clientes"), fetch_redirect_response=False)
        self.assertEqual(
            gateway.set_loyalty_settings.call_args.args[:3],
            (Decimal("0.75"), Decimal("150"), True),
        )

    def test_invalid_settings_are_refused_and_come_back(self):
        gateway = mock.Mock()
        with mock.patch("ventas.services.get_gateway", return_value=gateway):
            response = self.client.post(
                reverse("panel:lealtad_ajustes"), {"point_value_mxn": "x", "min_order_mxn": ""}
            )

        self.assertRedirects(response, reverse("panel:clientes"), fetch_redirect_response=False)
        gateway.set_loyalty_settings.assert_not_called()


class WeeklyLevelTextTests(TestCase):
    def test_clientes_says_the_level_is_by_the_week(self):
        sign_in_as_panel_admin(self.client)
        seed_program()

        response = self.client.get(reverse("panel:clientes"))

        self.assertContains(response, "La semana va de lunes a domingo")
        self.assertContains(response, "Desde (MXN en la semana)")


class ImpossibleValuesTests(TestCase):
    """A level from $-5 with 500 % was saved without a word: each number says its own limits."""

    def setUp(self):
        sign_in_as_panel_admin(self.client)
        seed_program()

    def said(self, name, data):
        gateway = mock.Mock()
        with mock.patch("ventas.services.get_gateway", return_value=gateway):
            response = self.client.post(reverse(name), data)
        self.assertEqual(gateway.method_calls, [])
        # The ones of earlier posts are still waiting for a page: the last one is of this post.
        return [str(message) for message in get_messages(response.wsgi_request)][-1:]

    def test_a_level_out_of_range_is_refused_with_its_reason(self):
        spend = "El gasto mínimo del nivel va de $0 en adelante, con dos decimales como máximo."
        percent = "El porcentaje en puntos va de 0.01 a 100, con dos decimales como máximo."
        for min_spend, earn_pct, reason in (
            ("-5", "3", spend),
            ("1000.555", "3", spend),
            ("", "3", spend),
            ("1000", "500", percent),
            ("1000", "0", percent),
            ("1000", "NaN", percent),
        ):
            with self.subTest(min_spend=min_spend, earn_pct=earn_pct):
                data = {"id": "", "name": "Oro", "min_spend_mxn": min_spend, "earn_pct": earn_pct}

                self.assertEqual(self.said("panel:lealtad_nivel", data), [reason])

    def test_the_program_out_of_range_is_refused_with_its_reason(self):
        value = "Cada punto vale más de $0, con dos decimales como máximo."
        minimum = "La compra mínima va de $0 en adelante, con dos decimales como máximo."
        for point_value, min_order, reason in (
            ("0", "100", value),
            ("-1", "100", value),
            ("1", "-1", minimum),
            ("1", "9999999", minimum),
        ):
            with self.subTest(point_value=point_value, min_order=min_order):
                data = {"point_value_mxn": point_value, "min_order_mxn": min_order}

                self.assertEqual(self.said("panel:lealtad_ajustes", data), [reason])


class ActionTests(TestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)
        seed_program()
        self.back = reverse("panel:clientes")

    def adjust(self, data):
        gateway = mock.Mock()
        with mock.patch("ventas.services.get_gateway", return_value=gateway):
            response = self.client.post(reverse("panel:lealtad_puntos"), data)
        return response, gateway

    def test_an_adjustment_goes_through_its_door_and_comes_back(self):
        response, gateway = self.adjust({"user_id": ANA, "points": "-20", "note": "Canje"})

        self.assertRedirects(response, self.back, fetch_redirect_response=False)
        self.assertEqual(gateway.adjust_loyalty_points.call_args.args[1:3], (-20, "Canje"))

    def test_a_redemption_takes_points_away_without_typing_a_minus(self):
        """The number keyboard of an iPhone has no minus sign: the movement says it."""
        for movement, typed, points in (
            ("canje", "20", -20),
            ("canje", "1,500", -1500),
            ("canje", "-20", -20),
            ("sumar", "20", 20),
        ):
            with self.subTest(movement=movement, typed=typed):
                _, gateway = self.adjust(
                    {"user_id": ANA, "movimiento": movement, "points": typed, "note": "Canje"}
                )

                self.assertEqual(gateway.adjust_loyalty_points.call_args.args[1], points)

    def test_an_adjustment_without_its_reason_is_refused_and_comes_back(self):
        response, gateway = self.adjust({"user_id": ANA, "points": "-20", "note": " "})

        self.assertRedirects(response, self.back, fetch_redirect_response=False)
        gateway.adjust_loyalty_points.assert_not_called()

    def test_tier_actions_return_to_clientes(self):
        gateway = mock.Mock()
        with mock.patch("ventas.services.get_gateway", return_value=gateway):
            saved = self.client.post(
                reverse("panel:lealtad_nivel"),
                {"id": "", "name": "Diamante", "min_spend_mxn": "20000", "earn_pct": "4"},
            )
            deleted = self.client.post(reverse("panel:lealtad_nivel_borrar"), {"id": "3"})

        for response in (saved, deleted):
            self.assertRedirects(response, reverse("panel:clientes"), fetch_redirect_response=False)
        self.assertEqual(gateway.delete_loyalty_tier.call_args.args[0], 3)

    def test_the_actions_need_a_panel_session_and_post(self):
        anonymous = self.client_class()
        for name in ("lealtad_ajustes", "lealtad_nivel", "lealtad_nivel_borrar", "lealtad_puntos"):
            with self.subTest(name=name):
                self.assertEqual(anonymous.post(reverse(f"panel:{name}"), {}).status_code, 302)
                self.assertEqual(self.client.get(reverse(f"panel:{name}")).status_code, 405)
