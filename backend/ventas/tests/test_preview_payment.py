"""The preview's payment door (team-lead, 2026-11-28): no new HTTP endpoint, no network.

Under config.settings_preview only, a fake provider answers a Checkout URL on
`https://checkout.stripe.com/c/pay/preview_<attempt>`, and the webhook secret is generated when
the preview starts and written to a 0600 file that nobody prints. The e2e signs a real
`checkout.session.completed` with it and posts it to the real webhook.
"""

import json
import os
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
        self.addCleanup(lambda: [p.unlink() for p in directory.glob("*")] and directory.rmdir())
        return directory / "carni-preview" / "webhook-secret"

    def test_the_secret_is_written_for_this_user_only_and_never_logged(self):
        path = self.secret_path()

        with self.assertNoLogs("ventas.payments", "DEBUG"):
            value = preview.preview_webhook_secret(path)

        self.assertGreaterEqual(len(value), 32)
        self.assertEqual(path.read_text(), value)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)

    def test_each_start_makes_a_new_secret(self):
        path = self.secret_path()

        self.assertNotEqual(preview.preview_webhook_secret(path), preview.preview_webhook_secret(path))
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)


class PreviewProviderTests(PaymentCase):
    def setUp(self):
        super().setUp()
        # The real provider factory, with the preview provider installed (as urls_preview does).
        for patcher in self._patchers if hasattr(self, "_patchers") else ():
            patcher.stop()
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
