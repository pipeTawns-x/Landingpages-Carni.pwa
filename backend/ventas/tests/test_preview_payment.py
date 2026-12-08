"""The preview's payment door (team-lead, 2026-11-28): no new HTTP endpoint, no network.

Under config.settings_preview only, a fake provider answers a Checkout URL on
`https://checkout.stripe.com/c/pay/preview_<attempt>`, and the webhook secret is generated when
the preview starts and written to a 0600 file that nobody prints. The e2e signs a real
`checkout.session.completed` with it and posts it to the real webhook.
"""

import json
import shutil
import stat
import tempfile
from pathlib import Path
from unittest import mock

from django.test import override_settings
from django.urls import reverse

from ventas.models import PanelOrder
from ventas.payments import gateway as provider_port
from ventas.payments import preview
from ventas.tests.test_payments import PaymentCase, sign


class PreviewSecretTests(PaymentCase):
    def secret_path(self):
        directory = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        return directory / "carni-preview" / "webhook-secret"

    def test_the_secret_is_written_for_this_user_only_and_never_logged(self):
        path = self.secret_path()

        with self.assertNoLogs("ventas.payments", "DEBUG"):
            value = preview.preview_webhook_secret(path)

        self.assertGreaterEqual(len(value), 32)
        self.assertEqual(path.read_text(), value)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)

    def test_two_settings_loads_in_a_row_keep_the_same_secret(self):
        # A management command under the preview settings must not rotate the running server's
        # secret (team-lead, 2026-11-28).
        path = self.secret_path()

        first = preview.preview_webhook_secret(path)

        self.assertEqual(preview.preview_webhook_secret(path), first)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_deleting_the_file_gives_a_new_secret(self):
        path = self.secret_path()
        first = preview.preview_webhook_secret(path)

        path.unlink()

        self.assertNotEqual(preview.preview_webhook_secret(path), first)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)


@override_settings(SETTINGS_MODULE="config.settings_preview")
class PreviewProviderTests(PaymentCase):
    def setUp(self):
        super().setUp()
        # The real provider factory, with the preview provider installed (as urls_preview does).
        mock.patch.stopall()
        mock.patch("ventas.services.get_gateway", return_value=self.gateway).start()
        self.addCleanup(mock.patch.stopall)
        preview.install()
        self.addCleanup(preview.uninstall)

    def test_it_never_reaches_the_network(self):
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("network")):
            response = self.checkout()

        self.assertEqual(response.status_code, 200, response.content)
        url = response.json()["url"]
        attempt = self.gateway.attempt()
        self.assertEqual(url, f"https://checkout.stripe.com/c/pay/preview_{attempt.pk}")
        self.assertEqual(attempt.session_id, f"cs_preview_{attempt.pk}")

    def test_uninstalled_the_real_provider_comes_back(self):
        preview.uninstall()

        self.assertIsInstance(provider_port.get_provider(), provider_port.StripeGateway)

    def test_a_signed_completed_event_gives_birth_to_the_paid_order(self):
        self.checkout()
        attempt = self.gateway.attempt()
        event = {
            "id": "evt_preview_1",
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": attempt.session_id,
                    "payment_status": "paid",
                    "amount_total": attempt.amount_minor,
                    "currency": attempt.currency,
                    "client_reference_id": str(attempt.pk),
                    "metadata": {"attempt_id": str(attempt.pk)},
                    "payment_intent": "pi_preview_1",
                }
            },
        }
        payload = json.dumps(event).encode()

        response = self.client.post(
            reverse("checkout:stripe_webhook"),
            payload,
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE=sign(payload),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(PanelOrder.objects.get().status, "confirmed")

    def test_a_refund_is_recorded_without_the_network(self):
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("network")):
            provider_port.get_provider().refund("pi_preview_1", "refund-1")

        self.assertEqual(preview.installed().refunds, [("pi_preview_1", "refund-1")])


@override_settings(SETTINGS_MODULE="config.settings")
class NeverOutsideThePreviewTests(PaymentCase):
    def test_install_refuses_outside_the_preview_settings(self):
        with self.assertRaises(RuntimeError):
            preview.install()
        self.assertIsNone(preview.installed())


@override_settings(SETTINGS_MODULE="config.settings_preview")
class PreviewRefundTests(PaymentCase):
    """The e2e refund in the preview, with the preview's own gateway double (config.urls_preview
    PreviewGateway) and provider: a full refund cancels the order and says so."""

    def setUp(self):
        super().setUp()
        # Importing the preview URLconf installs a process-wide fake gateway.
        # Restore the original after this isolated test, including when setup fails.
        from ventas import services

        self.addCleanup(setattr, services, "_gateway", services._gateway)
        from config.urls_preview import PreviewGateway

        mock.patch.stopall()
        self.gateway = PreviewGateway()
        mock.patch("ventas.services.get_gateway", return_value=self.gateway).start()
        self.addCleanup(mock.patch.stopall)
        preview.install()
        self.addCleanup(preview.uninstall)

    def test_a_full_refund_in_the_preview_cancels_and_says_so(self):
        from django.contrib.messages import get_messages

        from panel.tests import sign_in_as_panel_admin

        self.checkout()
        attempt = self.gateway.attempt()
        event = {
            "id": "evt_preview_refund",
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": attempt.session_id,
                    "payment_status": "paid",
                    "amount_total": attempt.amount_minor,
                    "currency": attempt.currency,
                    "client_reference_id": str(attempt.pk),
                    "metadata": {"attempt_id": str(attempt.pk)},
                    "payment_intent": "pi_preview_9",
                }
            },
        }
        payload = json.dumps(event).encode()
        self.client.post(
            reverse("checkout:stripe_webhook"),
            payload,
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE=sign(payload),
        )
        # The paid page survives a reload in the preview too (publico's junta finding).
        for _ in range(2):
            page = self.client.get(reverse("ventas:pedido_confirmado"))
            self.assertEqual(page.status_code, 200)
            self.assertIsNotNone(page.context["delivery_code"])
        sign_in_as_panel_admin(self.client)

        response = self.client.post(
            reverse("orders:reembolsar"),
            {"order": str(PanelOrder.objects.get().pk), "reason": "Prueba"},
        )

        said = [m.message for m in get_messages(response.wsgi_request)]
        self.assertIn("Reembolso completo; el pedido quedó cancelado. Va a la misma tarjeta.", said)
        self.assertEqual(PanelOrder.objects.get().status, "cancelled")
