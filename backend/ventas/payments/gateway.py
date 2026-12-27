"""The port to the payment provider and its Stripe adapter.

The domain (`checkout`, `webhook`) talks to `get_provider()`, which the tests replace with a
double. The adapter calls the Stripe API over HTTPS with the standard library: no new dependency
(the contract recommends the official SDK; installing it needs Eduardo's OK). It sends form
encoding with nested keys (`line_items[0][price_data][unit_amount]`), a pinned `Stripe-Version`,
a timeout, and an `Idempotency-Key` on every write, so a retry never creates a second session or
a second refund. Errors leave as `PaymentProviderError` without the response body (it can echo
request data); the status code is logged.
"""

import json
import logging
import math
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from ventas.payments import config

logger = logging.getLogger("ventas.payments")

API = "https://api.stripe.com/v1"
STRIPE_VERSION = "2024-06-20"  # pinned; change it only with a test of the new shape
TIMEOUT_SECONDS = 15


class PaymentProviderError(Exception):
    """The provider refused the call or could not be reached.

    `status` is the HTTP status of a refusal (None when Stripe could not be reached) and `code`
    the Stripe error code of the refusal (`charge_already_refunded`, ...), never the whole body.
    `never_sent` says there was no connection at all, so Stripe cannot have done anything.
    """

    def __init__(
        self,
        reason: str,
        *,
        status: int | None = None,
        code: str | None = None,
        never_sent: bool = False,
    ):
        super().__init__(reason)
        self.status = status
        self.code = code
        self.never_sent = never_sent


def _error_code(error: urllib.error.HTTPError) -> str | None:
    """Only `error.code` of Stripe's JSON body: the rest can echo request data."""
    try:
        code = json.loads(error.read() or b"{}").get("error", {}).get("code")
    except (ValueError, AttributeError, OSError):
        return None
    return code if isinstance(code, str) else None


@dataclass(frozen=True)
class CheckoutSession:
    session_id: str
    url: str


def _flatten(prefix, value, pairs):
    if isinstance(value, dict):
        for key, item in value.items():
            _flatten(f"{prefix}[{key}]" if prefix else key, item, pairs)
    elif isinstance(value, list | tuple):
        for index, item in enumerate(value):
            _flatten(f"{prefix}[{index}]", item, pairs)
    else:
        pairs.append((prefix, str(value)))


def form(params: dict) -> bytes:
    pairs: list[tuple[str, str]] = []
    _flatten("", params, pairs)
    return urllib.parse.urlencode(pairs).encode()


class StripeGateway:
    def __init__(self, secret_key: str) -> None:
        self._key = secret_key

    def _post(self, path: str, params: dict, idempotency_key: str) -> dict:
        request = urllib.request.Request(
            f"{API}{path}",
            data=form(params),
            method="POST",
            headers={
                "Authorization": f"Bearer {self._key}",
                "Content-Type": "application/x-www-form-urlencoded",
                "Idempotency-Key": idempotency_key,
                "Stripe-Version": STRIPE_VERSION,
            },
        )
        return self._send(request, path)

    def _get(self, path: str) -> dict:
        request = urllib.request.Request(
            f"{API}{path}",
            method="GET",
            headers={"Authorization": f"Bearer {self._key}", "Stripe-Version": STRIPE_VERSION},
        )
        return self._send(request, path)

    def _send(self, request: urllib.request.Request, path: str) -> dict:
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as answer:  # noqa: S310
                return json.loads(answer.read() or b"{}")
        except urllib.error.HTTPError as error:
            code = _error_code(error)
            logger.error("Stripe refused %s with HTTP %s (%s)", path, error.code, code)
            raise PaymentProviderError(f"http {error.code}", status=error.code, code=code) from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
            logger.error("Stripe could not be reached for %s: %s", path, type(error).__name__)
            # Any other failure can happen after Stripe got the request.
            never_sent = isinstance(
                getattr(error, "reason", None), socket.gaierror | ConnectionRefusedError
            )
            raise PaymentProviderError("unreachable", never_sent=never_sent) from None

    def create_checkout(
        self, *, attempt_id, currency, line_items, expires_at, success_url, cancel_url
    ) -> CheckoutSession:
        params = {
            "mode": "payment",
            "payment_method_types": ["card"],
            "client_reference_id": str(attempt_id),
            "metadata": {"attempt_id": str(attempt_id)},
            # Rounded up: Stripe wants a whole second at least 30 minutes after creation.
            "expires_at": math.ceil(expires_at.timestamp()),
            "locale": "es-419",
            "success_url": success_url,
            "cancel_url": cancel_url,
            "line_items": [
                {
                    "quantity": 1,
                    "price_data": {
                        "currency": currency,
                        "unit_amount": amount,
                        "product_data": {"name": name},
                    },
                }
                for name, amount in line_items
            ],
        }
        data = self._post("/checkout/sessions", params, f"checkout-{attempt_id}")
        if not data.get("id") or not data.get("url"):
            raise PaymentProviderError("a session without id or url")
        return CheckoutSession(data["id"], data["url"])

    def refund(
        self,
        payment_intent_id: str,
        idempotency_key: str,
        amount_minor: int | None = None,
        refund_id: int | None = None,
    ) -> dict:
        """Refund to the same card. `amount_minor` None refunds the whole charge; `refund_id` (the
        store's) goes in the metadata so `refund.updated` can name it. Returns Stripe's refund."""
        params = {"payment_intent": payment_intent_id}
        if amount_minor is not None:
            params["amount"] = amount_minor
        if refund_id is not None:
            params["metadata"] = {"refund_id": str(refund_id)}
        return self._post("/refunds", params, idempotency_key)

    def expire_checkout(self, session_id: str) -> dict:
        """Close an open session; Stripe refuses (400) one already expired or completed."""
        path = f"/checkout/sessions/{urllib.parse.quote(session_id, safe='')}/expire"
        return self._post(path, {}, f"expire-{session_id}")

    def retrieve_checkout(self, session_id: str) -> dict:
        """The session as Stripe sees it: `status` is open, complete or expired."""
        return self._get(f"/checkout/sessions/{urllib.parse.quote(session_id, safe='')}")


# The local preview installs its own provider here (`ventas.payments.preview`, only under
# config.settings_preview); everywhere else it stays None and Stripe is called.
_provider = None


def get_provider() -> StripeGateway:
    """The provider of this request. Raises `PaymentsNotConfigured` without the secret key."""
    if _provider is not None:
        return _provider
    return StripeGateway(config.secret("STRIPE_SECRET_KEY"))
