"""The short mark of a visitor: tells apart who insists without keeping any address."""

import hashlib
import hmac

from django.conf import settings


def huella(address, day):
    """Four characters that change with the address and with the day."""
    key = f"asistente-visita:{settings.SECRET_KEY}".encode()
    return hmac.new(key, f"{day}|{address}".encode(), hashlib.sha256).hexdigest()[:4]
