"""The delivery code of a paid order (docs/contratos/pagos-y-entrega.md §6, option (b)).

Six digits, derived, never stored in clear: `code = HMAC(key, "code|<order>|<nonce>") mod 10^6`
and only `HMAC(key, "verify|<order>|<code>")` is stored, with the nonce. The key is Django's
`salted_hmac` on SECRET_KEY with the salt `carni-delivery-code-v1` and sha256 (Eduardo approved
option (b), 2026-11-28): no new environment variable. Tradeoff: rotating SECRET_KEY voids the
codes still alive; they expire within the delivery window + 24 h anyway, and the administrator can
still close the order from the board. The customer's page can show the code again because it is
derived from the nonce; a copy of the database is not enough to know it (SECRET_KEY is not in it).

`redeem` is the one service for the counter (and, later, WhatsApp): the order and the code
together, five wrong tries lock it, single use, and `ready → delivered` in the same transaction
(`redeem_delivery_code`). The code is never logged.
"""

import re
import secrets
from datetime import timedelta

from django.utils import timezone
from django.utils.crypto import salted_hmac

from ventas import services
from ventas.models import ShopSettings

SALT = "carni-delivery-code-v1"
WARNING = "no compartas tu código hasta recibir tu pedido"
EXTRA_HOURS = 24
_QR = re.compile(r"CARNI:[0-9A-Za-z-]+:([0-9]{6})")
_CODE = re.compile(r"[0-9]{6}")


def _mac(value: str) -> bytes:
    return salted_hmac(SALT, value, algorithm="sha256").digest()


def code_for(order_id, nonce: bytes) -> str:
    """The six digits of an order, derived from its nonce."""
    number = int.from_bytes(_mac(f"code|{order_id}|{nonce.hex()}"), "big") % 10**6
    return f"{number:06d}"


def code_hmac(order_id, code: str) -> bytes:
    """What the database stores and compares: 32 bytes, bound to the order."""
    return _mac(f"verify|{order_id}|{code}")


def issue(order_id, gateway=None):
    """Issue (or re-issue) the code of a paid order; returns the plain code to show its owner."""
    gateway = gateway or services.get_gateway()
    nonce = secrets.token_bytes(16)
    code = code_for(order_id, nonce)
    window = ShopSettings.current().delivery_window_hours or 4
    expires_at = timezone.now() + timedelta(hours=window + EXTRA_HOURS)
    gateway.issue_delivery_code(order_id, code_hmac(order_id, code), nonce, expires_at)
    return code


def read_code(text: str) -> str | None:
    """Six digits typed, or the text of the QR (`CARNI:<order>:<code>`) a scanner types."""
    text = (text or "").strip()
    found = _QR.fullmatch(text)
    if found:
        return found.group(1)
    return text if _CODE.fullmatch(text) else None


def redeem(order_id, text: str, actor: str, channel: str = "counter", gateway=None) -> dict:
    """Validate a code; `{"result": ok|used|locked|expired|not_ready|wrong|not_found, ...}`."""
    gateway = gateway or services.get_gateway()
    code = read_code(text) or ""
    return gateway.redeem_delivery_code(order_id, code_hmac(order_id, code), actor, channel)
