"""The secrets of the payment, by name only: `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET`.

They come from the settings (which read `backend/.env` through the environment); this module
never reads a file. A missing one stops the payment with a log line that names it, never with a
default value.
"""

import logging

from django.conf import settings

logger = logging.getLogger("ventas.payments")


class PaymentsNotConfigured(Exception):
    """A secret of the payment is not set."""


def require_card_payment() -> None:
    """Paying by card is on only with both secrets: without the webhook one a customer would pay
    and no order would ever be born. The preview's simulated provider has both from its settings."""
    secret("STRIPE_SECRET_KEY")
    secret("STRIPE_WEBHOOK_SECRET")


def secret(name: str) -> str:
    value = (getattr(settings, name, "") or "").strip()
    if not value:
        logger.error("%s is not set (backend/.env): the card payment is off", name)
        raise PaymentsNotConfigured(name)
    return value
