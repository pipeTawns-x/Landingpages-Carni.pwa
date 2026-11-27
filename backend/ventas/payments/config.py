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


def secret(name: str) -> str:
    value = (getattr(settings, name, "") or "").strip()
    if not value:
        logger.error("%s is not set (backend/.env): the card payment is off", name)
        raise PaymentsNotConfigured(name)
    return value
