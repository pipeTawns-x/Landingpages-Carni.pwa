"""The payment of the local preview: a provider with no network and a secret nobody prints.

Only under `config.settings_preview` (team-lead, 2026-11-28): no new HTTP endpoint. The preview
installs `PreviewProvider` in place of Stripe; it answers a session on
`https://checkout.stripe.com/c/pay/preview_<attempt>` (so the F3 check of `payments.checkout`
still holds) and records refunds. The webhook secret is generated when the preview starts and
written to a file only this user can read; the e2e signs a real `checkout.session.completed` with
it and posts it to the real webhook, which checks the HMAC as always. The value is never logged.
"""

from django.conf import settings

from ventas.payments import gateway as provider_port
from ventas.payments.gateway import CheckoutSession
from ventas.payments.preview_secret import preview_webhook_secret  # noqa: F401  (re-exported)

PREVIEW_SETTINGS = "config.settings_preview"


class PreviewProvider:
    """The port of `ventas.payments.gateway`, answered on this machine with no network."""

    def __init__(self):
        self.refunds = []

    def create_checkout(
        self, *, attempt_id, currency, line_items, expires_at, success_url, cancel_url
    ):
        return CheckoutSession(
            f"cs_preview_{attempt_id}", f"https://checkout.stripe.com/c/pay/preview_{attempt_id}"
        )

    def refund(self, payment_intent_id, idempotency_key, amount_minor=None, refund_id=None):
        self.refunds.append((payment_intent_id, idempotency_key))
        return {"id": f"re_preview_{len(self.refunds)}", "status": "succeeded"}

    def expire_checkout(self, session_id):
        return {"id": session_id, "status": "expired"}

    def retrieve_checkout(self, session_id):
        return {"id": session_id, "status": "open"}


def install():
    """Put the preview provider in place of Stripe; refuses outside the preview settings."""
    if settings.SETTINGS_MODULE != PREVIEW_SETTINGS:
        raise RuntimeError("the preview provider only runs under config.settings_preview")
    provider_port._provider = PreviewProvider()  # noqa: SLF001


def uninstall():
    provider_port._provider = None  # noqa: SLF001


def installed():
    return provider_port._provider  # noqa: SLF001
