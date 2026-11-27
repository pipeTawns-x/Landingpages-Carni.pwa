"""The card payment of the store: start a Stripe Checkout session, and receive its webhook.

`POST /pagos/checkout/` is JSON with CSRF (`X-CSRFToken`), limited per IP and session before the
database is read, and answers `{"url"}`: the browser goes there with `window.location.assign`, so
the CSP (`form-action 'self'`) does not change. `POST /pagos/stripe/webhook/` is the one view
without CSRF: the HMAC signature over the raw body authenticates it; it has no limit per IP
(Stripe calls from many addresses). Contract: docs/contratos/pagos-y-entrega.md §2.

Each checkout whose body and customer validate runs the bounded sweep of §2.7
(`ventas.payments.sweep`, at most three calls to Stripe) before its own payment: expired unpaid
orders are cancelled, lost webhooks reconciled and pending refunds retried. A failing sweep is
logged and never blocks the payment of the person asking.
"""

import json
import logging

from django.core.exceptions import ValidationError
from django.db import DatabaseError
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from ventas import checkout_total, domain, services
from ventas.forms import store_phone_validator
from ventas.payments import checkout as payments
from ventas.payments import config, signature, sweep, webhook
from ventas.views import carrito
from ventas.views.comun import BodyRefused, json_body

logger = logging.getLogger("ventas.payments")

WEBHOOK_MAX_BYTES = 64 * 1024
NAME_MAX = 120
ADDRESS_MAX = 300
NOTES_MAX = 450
NOT_CONFIGURED = "El pago con tarjeta no está disponible por ahora. Inténtalo más tarde."
PROVIDER_FAILED = "No pudimos abrir el pago con tarjeta. Tu pedido no se cobró; intenta de nuevo."
INVALID_CUSTOMER = "Escribe tu nombre y un teléfono de al menos 7 dígitos."
INVALID_ADDRESS = "Escribe la dirección de entrega (máximo 300 caracteres)."


def _text(value, limit):
    return value.strip() if isinstance(value, str) and len(value.strip()) <= limit else None


def _customer(data):
    """The guest's name, phone and address, checked like the store's order form."""
    raw = data.get("customer") if isinstance(data.get("customer"), dict) else {}
    name, phone = _text(raw.get("name"), NAME_MAX), _text(raw.get("phone"), 20)
    if not name or not phone:
        return None, INVALID_CUSTOMER
    try:
        store_phone_validator(phone)
    except ValidationError:
        return None, INVALID_CUSTOMER
    delivery = data.get("delivery") if isinstance(data.get("delivery"), dict) else {}
    address = _text(delivery.get("address", ""), ADDRESS_MAX)
    if address is None or (delivery.get("type") == "delivery" and not address):
        return None, INVALID_ADDRESS
    notes = _text(data.get("notes", ""), NOTES_MAX) or ""
    return payments.Customer(name=name, phone=phone, address=address, notes=notes), None


@require_POST
def checkout(request):
    if carrito._throttled(request):
        return JsonResponse({"error": carrito.THROTTLED_MESSAGE}, status=429)
    try:
        data = json_body(request, checkout_total.MAX_BODY_BYTES)
    except BodyRefused as refused:
        return JsonResponse({"error": domain.GENERIC_REFUSAL}, status=refused.status)
    customer, problem = _customer(data)
    if customer is None:
        return JsonResponse({"error": problem, "code": "invalid_customer"}, status=400)
    _sweep()
    try:
        config.secret("STRIPE_SECRET_KEY")
        quote = carrito.quote_request(request, data)
        started = payments.start_checkout(quote, customer)
    except config.PaymentsNotConfigured:
        return JsonResponse({"error": NOT_CONFIGURED}, status=503)
    except checkout_total.QuoteRefused as refusal:
        status = 409 if refusal.code in _NOT_PAYABLE else 400
        return carrito.refusal_json(refusal, status=status)
    except payments.CheckoutFailed:
        return JsonResponse({"error": PROVIDER_FAILED}, status=502)
    except services.GatewayUnavailable:
        return JsonResponse({"error": domain.UNAVAILABLE_MESSAGE}, status=503)
    request.session[carrito.LAST_ORDER_KEY] = str(started.order_id)
    return JsonResponse({"url": started.url})


def _sweep():
    try:
        sweep.sweep(limit=sweep.REQUEST_LIMIT, stripe_calls=sweep.REQUEST_STRIPE_CALLS)
    except (services.GatewayError, services.GatewayUnavailable, DatabaseError):
        logger.exception("The sweep of unpaid orders failed; the checkout goes on")


# A quote that is well formed but cannot be paid now: 409, the cart can be changed and retried.
_NOT_PAYABLE = frozenset(
    {
        "insufficient_stock",
        "below_minimum_order",
        "above_maximum_order",
        "line_too_heavy",
        "too_many_pending",
    }
)


@csrf_exempt
@require_POST
def stripe_webhook(request):
    declared = request.META.get("CONTENT_LENGTH") or "0"
    if not declared.isdecimal() or int(declared) > WEBHOOK_MAX_BYTES:
        return JsonResponse({"error": "too large"}, status=413)
    payload = request.body
    if len(payload) > WEBHOOK_MAX_BYTES:
        return JsonResponse({"error": "too large"}, status=413)
    try:
        secret = config.secret("STRIPE_WEBHOOK_SECRET")
    except config.PaymentsNotConfigured:
        return JsonResponse({"error": "not configured"}, status=503)
    try:
        signature.verify(payload, request.META.get("HTTP_STRIPE_SIGNATURE"), secret)
        event = json.loads(payload)
    except (signature.SignatureError, ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "invalid signature"}, status=400)
    if not isinstance(event, dict):
        return JsonResponse({"error": "invalid event"}, status=400)
    try:
        outcome = webhook.handle(event)
    except webhook.EventIgnored:
        outcome = "ignored"
    except (services.GatewayError, services.GatewayUnavailable):
        logger.exception("Stripe event %s failed; Stripe will retry it", event.get("id"))
        return JsonResponse({"error": "retry"}, status=500)
    logger.info("Stripe event %s: %s", event.get("id"), outcome)
    return JsonResponse({"received": True})
