"""The manual check of `Stripe-Signature` (https://docs.stripe.com/webhooks, "Verify webhook
signatures manually" and "Preventing replay attacks").

The signed message is `t + "." + raw body`; HMAC-SHA256 with the endpoint secret; valid when ANY
`v1` entry matches, compared in constant time; `v0` entries are ignored; a timestamp more than
300 s away from now is refused (the tolerance of Stripe's libraries).
"""

import hashlib
import hmac
import time

TOLERANCE_SECONDS = 300


class SignatureError(Exception):
    """The webhook is not signed by Stripe with our secret, or it is too old to trust."""


def verify(payload: bytes, header: str | None, secret: str, now: int | None = None) -> None:
    if not header or not secret:
        raise SignatureError("missing signature")
    timestamp, candidates = None, []
    for part in header.split(","):
        key, _, value = part.strip().partition("=")
        if key == "t" and value.isdecimal():
            timestamp = int(value)
        elif key == "v1" and value:
            candidates.append(value)
    if timestamp is None or not candidates:
        raise SignatureError("malformed signature")
    now = int(time.time()) if now is None else now
    if abs(now - timestamp) > TOLERANCE_SECONDS:
        raise SignatureError("timestamp outside the tolerance")
    expected = hmac.new(
        secret.encode(), str(timestamp).encode() + b"." + payload, hashlib.sha256
    ).hexdigest()
    if not any(hmac.compare_digest(expected, candidate) for candidate in candidates):
        raise SignatureError("no matching signature")
