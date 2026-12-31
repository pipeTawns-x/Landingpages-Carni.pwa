"""T10: the delivery code (docs/contratos/pagos-y-entrega.md §6, Eduardo's option (b)).

Issued once the paid order is born; single use; stored only as an HMAC (salted_hmac on
SECRET_KEY, sha256) with its nonce; expires; five wrong tries lock it; validated from the panel.
"""

from datetime import timedelta

from django.db import models
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from ventas import delivery
from ventas.models import DeliveryCode, OrderRoute, PanelOrder
from ventas.tests.test_payments import WebhookCase


class DeliveryCodeCase(WebhookCase):
    def setUp(self):
        super().setUp()
        attempt = self.started()
        with self.assertLogs("ventas", "INFO") as self.logs:
            self.deliver(self.event(attempt))
        self.order = PanelOrder.objects.get()
        self.row = DeliveryCode.objects.get(order_id=self.order.pk)
        self.code = delivery.code_for(self.order.pk, bytes(self.row.nonce))

    def sign_in(self):
        from panel.tests import sign_in_as_panel_admin

        sign_in_as_panel_admin(self.client)

    def validate(self, code, client=None):
        return (client or self.client).post(
            reverse("orders:validar_codigo"), {"order": str(self.order.pk), "code": code}
        )

    def ready(self):
        self.gateway.set_order_status(self.order.pk, "preparing")
        self.gateway.set_order_status(self.order.pk, "ready")


class IssueTests(DeliveryCodeCase):
    def test_the_paid_order_gets_a_code_kept_only_as_an_hmac(self):
        self.assertEqual(len(bytes(self.row.code_hmac)), 32)
        self.assertEqual(len(bytes(self.row.nonce)), 16)
        self.assertRegex(self.code, r"^[0-9]{6}$")
        self.assertEqual(bytes(self.row.code_hmac), delivery.code_hmac(self.order.pk, self.code))
        self.assertNotIn(self.code, "\n".join(self.logs.output))
        self.assertGreater(self.row.expires_at, timezone.now() + timedelta(hours=24))

    def test_the_owner_sees_the_code_on_the_thank_you_page(self):
        response = self.client.get(reverse("ventas:pedido_confirmado"))

        self.assertEqual(response.context["delivery_code"], self.code)
        self.assertEqual(
            response.context["delivery_code_warning"],
            "no compartas tu código hasta recibir tu pedido",
        )

    def test_a_reload_of_the_thank_you_page_keeps_the_code(self):
        first = self.client.get(reverse("ventas:pedido_confirmado"))
        second = self.client.get(reverse("ventas:pedido_confirmado"))

        self.assertEqual((first.status_code, second.status_code), (200, 200))
        self.assertEqual(second.context["delivery_code"], self.code)

    def test_another_secret_key_gives_another_code(self):
        # Option (b): rotating SECRET_KEY voids the live codes (they expire within ~28 h).
        with override_settings(SECRET_KEY="another-secret-key-not-real"):
            self.assertNotEqual(delivery.code_for(self.order.pk, bytes(self.row.nonce)), self.code)


class RedeemTests(DeliveryCodeCase):
    def setUp(self):
        super().setUp()
        self.sign_in()

    def test_the_right_code_of_a_ready_order_delivers_it_once(self):
        self.ready()

        response = self.validate(self.code)

        self.assertRedirects(response, reverse("orders:board"), fetch_redirect_response=False)
        self.assertEqual(PanelOrder.objects.get().status, "delivered")
        self.assertIsNotNone(DeliveryCode.objects.get().used_at)
        self.validate(self.code)
        self.assertEqual(self.gateway.redeemed[-1], "used")

    def test_the_code_checked_on_the_panel_closes_the_trip_of_who_carried_it(self):
        self.ready()
        OrderRoute.objects.create(order_id=self.order.pk, staff_ref="luis", staff_name="Luis")

        self.validate("000000" if self.code != "000000" else "111111")
        self.assertIsNone(OrderRoute.objects.get().delivered_at)
        self.validate(self.code)

        self.assertIsNotNone(OrderRoute.objects.get().delivered_at)

    def test_an_order_not_ready_is_not_delivered(self):
        self.validate(self.code)

        self.assertEqual(self.gateway.redeemed, ["not_ready"])
        self.assertEqual(PanelOrder.objects.get().status, "confirmed")

    def test_five_wrong_codes_lock_it(self):
        self.ready()
        wrong = "000000" if self.code != "000000" else "111111"
        for _ in range(5):
            self.validate(wrong)

        self.validate(self.code)

        self.assertEqual(self.gateway.redeemed[-1], "locked")
        self.assertEqual(PanelOrder.objects.get().status, "ready")

    def test_an_expired_code_is_refused(self):
        self.ready()
        row = DeliveryCode.objects.get(pk=self.order.pk)
        row.expires_at = timezone.now() - timedelta(minutes=1)
        models.Model.save(row, update_fields=["expires_at"])  # what time does to the row

        self.validate(self.code)

        self.assertEqual(self.gateway.redeemed[-1], "expired")
        self.assertEqual(PanelOrder.objects.get().status, "ready")

    def test_the_qr_text_is_accepted(self):
        self.ready()

        self.validate(f"CARNI:{str(self.order.pk)[:8]}:{self.code}")

        self.assertEqual(PanelOrder.objects.get().status, "delivered")

    def test_a_customer_validates_nothing(self):
        self.ready()

        response = self.validate(self.code, client=self.client_class())

        self.assertEqual(response.status_code, 302)
        self.assertEqual(PanelOrder.objects.get().status, "ready")
        self.assertEqual(self.gateway.redeemed, [])


class CodeResultTagTests(DeliveryCodeCase):
    """panel-ui draws `data-code-result` on these messages; publico's e2e reads it."""

    def test_every_message_of_the_validation_is_tagged_code_result(self):
        from django.contrib.messages import get_messages

        self.sign_in()
        self.ready()
        for code in ("000000" if self.code != "000000" else "111111", self.code, self.code):
            with self.subTest(code=code):
                response = self.validate(code)
                tags = [m.tags for m in get_messages(response.wsgi_request)]
                self.assertTrue(tags and all("code-result" in t for t in tags), tags)


class PointsOnDeliveryTests(DeliveryCodeCase):
    """20261128000010: `award_order_points` runs once the order is delivered (safe twice)."""

    def test_a_delivered_order_is_offered_its_points(self):
        self.sign_in()
        self.ready()

        self.validate(self.code)

        self.assertEqual(self.gateway.awarded, [self.order.pk])

    def test_a_wrong_code_awards_nothing(self):
        self.sign_in()
        self.ready()

        self.validate("000000" if self.code != "000000" else "111111")

        self.assertEqual(self.gateway.awarded, [])
