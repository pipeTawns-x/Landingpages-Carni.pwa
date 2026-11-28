"""Card payment with Stripe Checkout: the order is born paid (docs/contratos/pagos-y-entrega.md).

Eduardo's rule 1: "no se levanta ningún pedido, no se levanta absolutamente nada, ni se aparta
nada si no se paga". Before the payment only a checkout attempt exists, invisible to the panel;
the signed, idempotent `checkout.session.completed` webhook creates the paid order and deducts
the stock. Rule 2: a sale is never refused for stock; a short order is flagged second batch.

No test reaches the network: the provider is a double of the port (`ventas.payments.gateway`)
and the database functions are a double of `ventas.services` (`ventas.tests.payment_doors`).
Signatures are real HMACs made here with a test secret.
"""

import hashlib
import hmac
import io
import json
import math
import time
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.core.cache import cache
from django.db import models
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from inventory.models import Product
from ventas.models import (
    OrderPayment,
    PanelOrder,
    PaymentEvent,
    ShopSettings,
    StockMovement,
)
from ventas.payments import gateway as stripe_gateway
from ventas.payments import signature
from ventas.payments.gateway import CheckoutSession, PaymentProviderError
from ventas.services import GatewayError
from ventas.tests.payment_doors import PaymentDoors
from ventas.tests.test_checkout_total import StubGateway, make_catalogue

WEBHOOK_SECRET = "test-signing-secret-not-real"
SECRET_KEY = "test-stripe-key-not-real"
TRANSITIONS = {
    "confirmed": ("preparing", "cancelled"),
    "preparing": ("ready", "cancelled"),
    "ready": ("delivered", "cancelled"),
}


def sign(payload: bytes, secret=WEBHOOK_SECRET, at=None):
    at = int(time.time()) if at is None else at
    mac = hmac.new(secret.encode(), f"{at}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={at},v1={mac}"


class OrderGateway(PaymentDoors, StubGateway):
    """The database functions of the payment, applied to the mirror the tests read."""

    def set_order_status(self, order_id, status, actor=None):
        row = PanelOrder.objects.get(pk=order_id)
        if status not in TRANSITIONS.get(row.status, ()):
            raise GatewayError("invalid_transition")
        row.status = status
        models.Model.save(row, update_fields=["status"])
        return status


class FakeProvider:
    def __init__(self):
        self.sessions = []
        self.refunds = []
        self.calls = []  # every call that reaches Stripe, in order
        self.fail = None

    def create_checkout(self, **request):
        self.calls.append(("create", request["attempt_id"]))
        if self.fail:
            raise self.fail
        self.sessions.append(request)
        session_id = f"cs_test_{len(self.sessions)}"
        return CheckoutSession(session_id, f"https://checkout.stripe.com/c/pay/{session_id}")

    def refund(self, payment_intent_id, idempotency_key):
        self.calls.append(("refund", payment_intent_id))
        self.refunds.append((payment_intent_id, idempotency_key))

    def expire_checkout(self, session_id):
        self.calls.append(("expire", session_id))

    def retrieve_checkout(self, session_id):
        self.calls.append(("retrieve", session_id))


@override_settings(
    ROOT_URLCONF="ventas.tests.urls_payments",
    STRIPE_SECRET_KEY=SECRET_KEY,
    STRIPE_WEBHOOK_SECRET=WEBHOOK_SECRET,
)
class PaymentCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.store = make_catalogue()
        cls.pierna = cls.store["pierna"]

    def setUp(self):
        cache.clear()
        self.gateway = OrderGateway()
        self.provider = FakeProvider()
        for target, value in (
            ("ventas.services.get_gateway", self.gateway),
            ("ventas.payments.gateway.get_provider", self.provider),
        ):
            patcher = mock.patch(target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def body(self, **overrides):
        return {
            "currency": "MXN",
            "customer": {"name": "Ana López", "phone": "444 123 4567"},
            "delivery": {"type": "pickup"},
            "items": [{"product_id": self.pierna.pk, "mode": "weight", "grams": 1000}],
            **overrides,
        }

    def checkout(self, body=None, client=None):
        client = client or self.client
        return client.post(
            reverse("checkout:pagos_checkout"),
            json.dumps(self.body() if body is None else body),
            content_type="application/json",
        )

    def started(self, body=None):
        """Start a checkout and return its attempt, the only row that exists before the payment."""
        response = self.checkout(body)
        self.assertEqual(response.status_code, 200, response.content)
        return self.gateway.attempt(f"cs_test_{len(self.provider.sessions)}")


class CheckoutTests(PaymentCase):
    def test_it_answers_the_url_of_checkout_and_never_redirects(self):
        response = self.checkout()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"url": "https://checkout.stripe.com/c/pay/cs_test_1"})

    def test_no_order_exists_before_the_webhook(self):
        # Rule 1: before the payment only the attempt exists; no order, no payment row, no stock.
        response = self.checkout()

        self.assertEqual(response.status_code, 200)
        self.assertFalse(PanelOrder.objects.exists())
        self.assertFalse(OrderPayment.objects.exists())
        self.assertFalse(StockMovement.objects.exists())
        self.assertEqual(Product.objects.get(pk=self.pierna.pk).stock, Decimal("10.000"))
        attempt = self.gateway.attempt()
        self.assertEqual(attempt.status, "open")
        self.assertIsNone(attempt.order_id)
        self.assertEqual(attempt.total_mxn, Decimal("300.00"))
        self.assertEqual(attempt.amount_minor, 30000)
        self.assertEqual(attempt.currency, "mxn")
        self.assertEqual(attempt.session_id, "cs_test_1")
        opened = self.gateway.opened[0]
        self.assertEqual(opened["channel"], "web")
        self.assertEqual(opened["provider"], "stripe")
        self.assertIsNone(opened["user_id"])
        self.assertEqual(
            opened["lines"],
            [
                {
                    "product_id": self.pierna.pk,
                    "sale_mode": "weight",
                    "quantity_kg": "1.000",
                    "pieces": None,
                    "unit_price": "300.00",
                    "line_total_mxn": "300.00",
                    "discount_mxn": "0.00",
                }
            ],
        )

    def created_at_the_provider(self):
        """Record the moment the provider creates each session (Stripe counts from there)."""
        moments, create = [], self.provider.create_checkout

        def create_and_note(**request):
            moments.append(timezone.now())
            return create(**request)

        self.provider.create_checkout = create_and_note
        return moments

    def test_the_session_lasts_at_least_30_minutes(self):
        created = self.created_at_the_provider()

        self.checkout()

        sent = self.provider.sessions[0]["expires_at"]
        self.assertGreaterEqual(sent, created[0] + timedelta(minutes=30))
        self.assertLess(sent, created[0] + timedelta(minutes=35))
        self.assertEqual(sent.microsecond, 0, "a whole second, never truncated below 30 min")
        self.assertEqual(self.gateway.attempt().expires_at, sent)

    def test_the_session_follows_the_checkout_minutes_of_the_panel(self):
        ShopSettings.objects.create(checkout_minutes=45)
        created = self.created_at_the_provider()

        self.checkout()

        sent = self.provider.sessions[0]["expires_at"]
        self.assertGreaterEqual(sent, created[0] + timedelta(minutes=45))
        self.assertLess(sent, created[0] + timedelta(minutes=50))

    def test_the_longest_session_stays_within_24_hours_of_its_creation(self):
        ShopSettings.objects.create(checkout_minutes=1440)
        before = timezone.now()

        self.checkout()

        sent = self.provider.sessions[0]["expires_at"]
        self.assertLessEqual(sent, before + timedelta(hours=24))
        self.assertGreater(sent, before + timedelta(hours=23, minutes=59))

    def test_the_session_carries_the_attempt_the_lines_and_the_urls(self):
        self.checkout()

        attempt = self.gateway.attempt()
        session = self.provider.sessions[0]
        self.assertEqual(session["attempt_id"], attempt.pk)
        self.assertEqual(session["currency"], "mxn")
        self.assertEqual(sum(amount for _, amount in session["line_items"]), 30000)
        self.assertEqual(
            session["success_url"].split("?")[0], "http://store.test/pedido/confirmado/"
        )
        self.assertEqual(session["cancel_url"], "http://store.test/carrito/")
        self.assertEqual(self.client.session["tienda_ultimo_intento"], str(attempt.pk))

    def test_the_delivery_fee_is_a_line_of_its_own(self):
        from ventas.models import DeliveryZone

        zone = DeliveryZone.objects.create(
            name="Centro", from_km=Decimal("0"), to_km=Decimal("5"), fee=Decimal("50.00")
        )
        body = self.body(delivery={"type": "delivery", "zone_id": zone.pk, "address": "Calle 1"})

        self.checkout(body)

        amounts = [amount for _, amount in self.provider.sessions[0]["line_items"]]
        self.assertEqual(amounts, [30000, 5000])
        self.assertEqual(self.gateway.attempt().amount_minor, 35000)

    def test_short_stock_never_refuses_the_payment(self):
        # Rule 2: 20 kg against 10 in stock still opens the payment.
        body = self.body(items=[{"product_id": self.pierna.pk, "mode": "weight", "grams": 20_000}])

        response = self.checkout(body)

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.gateway.attempt().amount_minor, 600000)

    def test_a_quote_below_the_minimum_creates_nothing(self):
        # 10 g of pierna is 3 MXN, below what Stripe can charge.
        body = self.body(items=[{"product_id": self.pierna.pk, "mode": "weight", "grams": 10}])

        response = self.checkout(body)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "below_minimum_order")
        self.assertEqual(self.gateway.opened, [])

    def test_a_failing_provider_abandons_the_attempt_and_answers_502(self):
        self.provider.fail = PaymentProviderError("timeout")

        response = self.checkout()

        self.assertEqual(response.status_code, 502)
        attempt = self.gateway.attempt()
        self.assertEqual(attempt.status, "abandoned")
        self.assertIsNone(attempt.session_id)
        self.assertFalse(PanelOrder.objects.exists())

    def test_the_checkout_calls_stripe_once_and_sweeps_nothing(self):
        self.checkout()

        self.assertEqual([call for call, _ in self.provider.calls], ["create"])

    def test_a_guest_needs_a_name_and_a_phone(self):
        for customer in ({}, {"name": "Ana", "phone": "12"}, {"name": "", "phone": "4441234567"}):
            with self.subTest(customer=customer):
                response = self.checkout(self.body(customer=customer))
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.gateway.opened, [])

    def test_csrf_is_required(self):
        response = self.checkout(client=Client(enforce_csrf_checks=True))

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.gateway.opened, [])

    def test_the_limit_answers_429_before_reading_the_database(self):
        with (
            mock.patch("ventas.views.pagos.carrito._throttled", return_value=True),
            self.assertNumQueries(0),
        ):
            response = self.checkout()

        self.assertEqual(response.status_code, 429)

    def test_without_the_secret_key_it_says_so_and_creates_nothing(self):
        with override_settings(STRIPE_SECRET_KEY=""), self.assertLogs("ventas.payments") as logs:
            response = self.checkout()

        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.gateway.opened, [])
        self.assertIn("STRIPE_SECRET_KEY", "\n".join(logs.output))


class SignatureTests(TestCase):
    PAYLOAD = b'{"id":"evt_1"}'

    def verify(self, header, payload=PAYLOAD, now=None):
        return signature.verify(payload, header, WEBHOOK_SECRET, now=now)

    def test_a_valid_signature_passes(self):
        self.verify(sign(self.PAYLOAD))

    def test_refusals(self):
        now = int(time.time())
        cases = {
            "no header": None,
            "empty": "",
            "wrong secret": sign(self.PAYLOAD, secret="another-signing-secret-not-real"),
            "301 s old": sign(self.PAYLOAD, at=now - 301),
            "301 s ahead": sign(self.PAYLOAD, at=now + 301),
            "only v0": sign(self.PAYLOAD).replace("v1=", "v0="),
            "no t": sign(self.PAYLOAD).split(",", 1)[1],
        }
        for name, header in cases.items():
            with self.subTest(name), self.assertRaises(signature.SignatureError):
                self.verify(header, now=now)

    def test_a_body_changed_by_one_byte_is_refused(self):
        header = sign(self.PAYLOAD)
        with self.assertRaises(signature.SignatureError):
            self.verify(header, payload=self.PAYLOAD.replace(b"1", b"2"))

    def test_one_matching_v1_among_several_is_enough(self):
        good = sign(self.PAYLOAD)
        at, mac = good.split(",")
        self.verify(f"{at},v1={'0' * 64},{mac}")


class WebhookCase(PaymentCase):
    def event(self, attempt, event_id="evt_1", kind="checkout.session.completed", **session):
        data = {
            "id": session.pop("id", attempt.session_id),
            "object": "checkout.session",
            "payment_status": "paid",
            "amount_total": attempt.amount_minor,
            "currency": attempt.currency,
            "client_reference_id": str(attempt.pk),
            "metadata": {"attempt_id": str(attempt.pk)},
            "payment_intent": "pi_test_1",
            **session,
        }
        return {"id": event_id, "type": kind, "data": {"object": data}}

    def deliver(self, event, header=None, raw=None):
        payload = raw if raw is not None else json.dumps(event).encode()
        return Client(enforce_csrf_checks=True).post(
            reverse("checkout:stripe_webhook"),
            payload,
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE=sign(payload) if header is None else header,
        )

    def stock(self, product=None):
        return Product.objects.get(pk=(product or self.pierna).pk).stock


class WebhookSecurityTests(WebhookCase):
    def test_a_bad_signature_is_400_and_creates_no_order(self):
        attempt = self.started()

        response = self.deliver(self.event(attempt), header="t=1,v1=00")

        self.assertEqual(response.status_code, 400)
        self.assertFalse(PanelOrder.objects.exists())
        self.assertFalse(PaymentEvent.objects.exists())
        self.assertEqual(self.gateway.attempt().status, "open")

    def test_it_needs_no_csrf_token_but_only_post(self):
        attempt = self.started()
        self.assertEqual(self.deliver(self.event(attempt)).status_code, 200)
        self.assertEqual(self.client.get(reverse("checkout:stripe_webhook")).status_code, 405)

    def test_without_the_webhook_secret_nothing_is_processed(self):
        attempt = self.started()
        with override_settings(STRIPE_WEBHOOK_SECRET=""), self.assertLogs("ventas.payments"):
            response = self.deliver(self.event(attempt))

        self.assertEqual(response.status_code, 503)
        self.assertFalse(PanelOrder.objects.exists())

    def test_a_huge_body_is_413(self):
        raw = b" " * (65 * 1024)
        self.assertEqual(self.deliver(None, raw=raw).status_code, 413)


class WebhookCreatesThePaidOrderTests(WebhookCase):
    def test_the_webhook_creates_exactly_one_paid_order(self):
        attempt = self.started()

        response = self.deliver(self.event(attempt))

        self.assertEqual(response.status_code, 200)
        order = PanelOrder.objects.get()
        self.assertEqual(order.status, "confirmed")
        self.assertEqual(order.total_mxn, Decimal("300.00"))
        self.assertEqual(order.payment_method, "tarjeta")
        self.assertEqual(order.channel, "web")
        self.assertFalse(order.second_batch)
        payment = OrderPayment.objects.get()
        self.assertEqual(payment.order_id, order.pk)
        self.assertEqual(payment.status, "paid")
        self.assertEqual(payment.payment_intent_id, "pi_test_1")
        self.assertIsNotNone(payment.paid_at)
        self.assertEqual((attempt.status, attempt.order_id), ("completed", order.pk))
        self.assertEqual(self.stock(), Decimal("9.000"))
        movement = StockMovement.objects.get()
        self.assertEqual((movement.delta, movement.reason), (Decimal("-1.000"), "sale"))
        self.assertEqual(movement.order_id, order.pk)

    def test_the_same_event_replayed_creates_one_order(self):
        attempt = self.started()

        self.deliver(self.event(attempt))
        response = self.deliver(self.event(attempt))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(PanelOrder.objects.count(), 1)
        self.assertEqual(PaymentEvent.objects.count(), 1)
        self.assertEqual(self.stock(), Decimal("9.000"))

    def test_another_event_of_a_completed_session_changes_nothing(self):
        attempt = self.started()
        self.deliver(self.event(attempt))

        response = self.deliver(self.event(attempt, event_id="evt_2"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(PanelOrder.objects.count(), 1)
        self.assertEqual(self.stock(), Decimal("9.000"))
        self.assertEqual(self.provider.refunds, [])

    def test_the_decision_is_one_call_to_the_locking_door(self):
        # The row locks (the attempt, then the products by ascending id) and the deduction live in
        # complete_checkout_attempt; their concurrency is proven by the pgTAP file of datos.
        attempt = self.started()

        self.deliver(self.event(attempt))

        self.assertEqual(
            self.gateway.completed,
            [("evt_1", "cs_test_1", attempt.pk, attempt.amount_minor, "mxn", "pi_test_1")],
        )

    def test_the_second_buyer_of_the_last_kilo_gets_an_order_flagged_second_batch(self):
        Product.objects.filter(pk=self.pierna.pk).update(stock=Decimal("1.000"))
        first = self.started()
        second = self.started()

        self.deliver(self.event(first, event_id="evt_a"))
        response = self.deliver(self.event(second, event_id="evt_b", payment_intent="pi_test_2"))

        self.assertEqual(response.status_code, 200)
        orders = {o.pk: o for o in PanelOrder.objects.all()}
        self.assertFalse(orders[first.order_id].second_batch)
        self.assertTrue(orders[second.order_id].second_batch)
        self.assertEqual(orders[second.order_id].status, "confirmed")
        self.assertEqual(self.stock(), Decimal("0.000"))
        self.assertEqual(self.provider.refunds, [])

    def test_a_different_amount_currency_or_attempt_is_a_mismatch_without_order(self):
        for field, value in (
            ("amount_total", 1),
            ("currency", "usd"),
            ("client_reference_id", "x"),
        ):
            with self.subTest(field=field):
                attempt = self.started()
                event = self.event(attempt, event_id=f"evt_{field}", **{field: value})

                response = self.deliver(event)

                self.assertEqual(response.status_code, 200)
                self.assertEqual(attempt.status, "mismatch")
        self.assertFalse(PanelOrder.objects.exists())
        self.assertEqual(self.stock(), Decimal("10.000"))

    def test_an_unpaid_session_completed_creates_no_order(self):
        attempt = self.started()

        self.deliver(self.event(attempt, payment_status="unpaid"))

        self.assertFalse(PanelOrder.objects.exists())

    def test_the_thank_you_page_finds_the_order_through_the_attempt(self):
        attempt = self.started()
        self.deliver(self.event(attempt))

        response = self.client.get(reverse("ventas:pedido_confirmado"))

        self.assertEqual(response.status_code, 200)
        order = PanelOrder.objects.get()
        # The context names the confirmation template reads (contract §0.3).
        self.assertIs(response.context["processing"], False)
        self.assertEqual(response.context["order"].pk, order.pk)
        self.assertEqual(response.context["short_id"], str(order.pk)[:8])
        self.assertEqual(response.context["delivery_label"], "Recoger en tienda")

    def test_the_thank_you_page_asks_the_door_never_the_attempts_table(self):
        # checkout_attempts has no privilege for the django role: only checkout_attempt_result.
        attempt = self.started()
        self.deliver(self.event(attempt))

        self.client.get(reverse("ventas:pedido_confirmado"))

        self.assertEqual(self.gateway.results, [str(attempt.pk)])

    def test_the_thank_you_page_before_the_webhook_says_the_payment_is_processing(self):
        self.started()

        response = self.client.get(reverse("ventas:pedido_confirmado"))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["processing"])
        self.assertIsNone(response.context["order"])
        self.assertFalse(PanelOrder.objects.exists())


class WebhookExpiryTests(WebhookCase):
    def test_a_late_payment_of_an_expired_attempt_still_creates_the_order(self):
        # 20261128000001: "the money is in", so the paid order is born even after the expiry.
        attempt = self.started()
        self.deliver(self.event(attempt, event_id="evt_exp", kind="checkout.session.expired"))

        response = self.deliver(self.event(attempt, event_id="evt_late"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(PanelOrder.objects.get().status, "confirmed")
        self.assertEqual(attempt.status, "completed")

    def test_an_expired_session_closes_the_attempt_and_creates_nothing(self):
        attempt = self.started()

        response = self.deliver(self.event(attempt, kind="checkout.session.expired"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(attempt.status, "expired")
        self.assertFalse(PanelOrder.objects.exists())
        self.assertEqual(self.stock(), Decimal("10.000"))

    def test_an_unknown_event_type_is_200_without_effect(self):
        attempt = self.started()

        response = self.deliver(self.event(attempt, kind="charge.succeeded"))

        self.assertEqual(response.status_code, 200)
        self.assertFalse(PanelOrder.objects.exists())
        self.assertFalse(PaymentEvent.objects.exists())

    def test_a_session_nobody_created_is_200_without_effect(self):
        attempt = self.started()

        response = self.deliver(self.event(attempt, id="cs_unknown"))

        self.assertEqual(response.status_code, 200)
        self.assertFalse(PanelOrder.objects.exists())


class StripeGatewayTests(TestCase):
    """The adapter speaks to the Stripe API over HTTPS with the standard library (no SDK)."""

    def response(self, body):
        answer = mock.MagicMock()
        answer.__enter__.return_value = io.BytesIO(json.dumps(body).encode())
        return answer

    def test_create_checkout_sends_the_contract_fields(self):
        attempt_id = uuid.uuid4()
        expires_at = timezone.now() + timedelta(minutes=30)
        adapter = stripe_gateway.StripeGateway(SECRET_KEY)
        answer = self.response({"id": "cs_test_9", "url": "https://checkout.stripe.com/x"})
        with mock.patch("urllib.request.urlopen", return_value=answer) as urlopen:
            session = adapter.create_checkout(
                attempt_id=attempt_id,
                currency="mxn",
                line_items=[("Pierna", 30000)],
                expires_at=expires_at,
                success_url="http://store.test/ok",
                cancel_url="http://store.test/carrito/",
            )

        self.assertEqual(session, CheckoutSession("cs_test_9", "https://checkout.stripe.com/x"))
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.stripe.com/v1/checkout/sessions")
        self.assertEqual(request.get_header("Authorization"), f"Bearer {SECRET_KEY}")
        self.assertEqual(request.get_header("Idempotency-key"), f"checkout-{attempt_id}")
        self.assertEqual(urlopen.call_args.kwargs["timeout"], stripe_gateway.TIMEOUT_SECONDS)
        from urllib.parse import parse_qs

        form = parse_qs(request.data.decode())
        self.assertEqual(form["mode"], ["payment"])
        self.assertEqual(form["payment_method_types[0]"], ["card"])
        self.assertEqual(form["client_reference_id"], [str(attempt_id)])
        self.assertEqual(form["metadata[attempt_id]"], [str(attempt_id)])
        self.assertEqual(form["expires_at"], [str(math.ceil(expires_at.timestamp()))])
        self.assertEqual(form["line_items[0][price_data][unit_amount]"], ["30000"])
        self.assertEqual(form["line_items[0][price_data][currency]"], ["mxn"])
        self.assertEqual(form["line_items[0][price_data][product_data][name]"], ["Pierna"])
        self.assertEqual(form["line_items[0][quantity]"], ["1"])
        self.assertEqual(form["locale"], ["es-419"])

    def test_the_deadline_is_rounded_up_to_the_second_never_down(self):
        expires_at = timezone.now().replace(microsecond=400_000) + timedelta(minutes=30)
        adapter = stripe_gateway.StripeGateway(SECRET_KEY)
        answer = self.response({"id": "cs_test_9", "url": "https://checkout.stripe.com/x"})
        with mock.patch("urllib.request.urlopen", return_value=answer) as urlopen:
            adapter.create_checkout(
                attempt_id=uuid.uuid4(),
                currency="mxn",
                line_items=[("Pierna", 30000)],
                expires_at=expires_at,
                success_url="http://store.test/ok",
                cancel_url="http://store.test/carrito/",
            )

        from urllib.parse import parse_qs

        form = parse_qs(urlopen.call_args.args[0].data.decode())
        self.assertEqual(form["expires_at"], [str(int(expires_at.timestamp()) + 1)])

    def test_a_refused_call_keeps_the_status_and_the_stripe_error_code(self):
        import urllib.error

        body = io.BytesIO(json.dumps({"error": {"code": "charge_already_refunded"}}).encode())
        refusal = urllib.error.HTTPError("https://api.stripe.com/v1/refunds", 400, "", {}, body)
        adapter = stripe_gateway.StripeGateway(SECRET_KEY)
        with (
            mock.patch("urllib.request.urlopen", side_effect=refusal),
            self.assertRaises(PaymentProviderError) as caught,
            self.assertLogs("ventas.payments", "ERROR"),
        ):
            adapter.refund("pi_1", "refund-pi_1")

        self.assertEqual(caught.exception.status, 400)
        self.assertEqual(caught.exception.code, "charge_already_refunded")

    def test_a_session_is_expired_and_read_back(self):
        adapter = stripe_gateway.StripeGateway(SECRET_KEY)
        answer = self.response({"id": "cs_1", "status": "expired"})
        with mock.patch("urllib.request.urlopen", return_value=answer) as urlopen:
            self.assertEqual(adapter.expire_checkout("cs_1")["status"], "expired")
        request = urlopen.call_args.args[0]
        self.assertEqual(
            request.full_url, "https://api.stripe.com/v1/checkout/sessions/cs_1/expire"
        )
        self.assertEqual(request.get_header("Idempotency-key"), "expire-cs_1")

        answer = self.response({"id": "cs_1", "status": "complete"})
        with mock.patch("urllib.request.urlopen", return_value=answer) as urlopen:
            self.assertEqual(adapter.retrieve_checkout("cs_1")["status"], "complete")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(request.full_url, "https://api.stripe.com/v1/checkout/sessions/cs_1")

    def test_a_refusal_or_a_network_error_is_a_provider_error(self):
        import urllib.error

        adapter = stripe_gateway.StripeGateway(SECRET_KEY)
        for error in (urllib.error.URLError("down"), TimeoutError()):
            with (
                self.subTest(error=error),
                mock.patch("urllib.request.urlopen", side_effect=error),
                self.assertRaises(PaymentProviderError),
                self.assertLogs("ventas.payments", "ERROR"),
            ):
                adapter.refund("pi_1", "refund-pi_1")

    def test_a_refund_sends_its_idempotency_key(self):
        adapter = stripe_gateway.StripeGateway(SECRET_KEY)
        with mock.patch("urllib.request.urlopen", return_value=self.response({})) as urlopen:
            adapter.refund("pi_1", "refund-pi_1")

        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.stripe.com/v1/refunds")
        self.assertEqual(request.get_header("Idempotency-key"), "refund-pi_1")
        self.assertEqual(request.data, b"payment_intent=pi_1")


class DatosContractTests(PaymentCase):
    """What 20261128000001_pedido_nace_pagado.sql asks of Django."""

    def test_no_django_model_reads_the_checkout_attempts(self):
        # The django role has NO privilege on checkout_attempts: rule 1 holds in the database.
        from django.apps import apps

        tables = {model._meta.db_table for model in apps.get_models()}

        self.assertNotIn("checkout_attempts", tables)

    def test_the_rate_goes_to_the_attempt_with_four_decimals(self):
        # orders.fx_rate_used is numeric(12,4): the quote and the attempt use the same rate.
        self.gateway.house_rate = Decimal("18.23784")

        response = self.checkout(self.body(currency="USD"))

        self.assertEqual(response.status_code, 200, response.content)
        opened = self.gateway.opened[0]
        self.assertEqual(opened["fx_rate"], Decimal("18.2378"))
        self.assertEqual(self.gateway.attempt().total_usd, Decimal("16.45"))  # 300 / 18.2378

    def test_the_panel_order_carries_what_is_owed(self):
        Product.objects.filter(pk=self.pierna.pk).update(stock=Decimal("0.400"))
        attempt = self.started()

        WebhookCase.deliver(self, WebhookCase.event(self, attempt))

        order = PanelOrder.objects.get()
        self.assertTrue(order.second_batch)
        self.assertEqual(
            order.shortfalls,
            [{"product_id": self.pierna.pk, "product_name": "Pierna", "short_qty": "0.600"}],
        )


class CheckoutUrlTests(PaymentCase):
    """F3: the browser is only ever sent to Stripe Checkout, never to a URL the provider names."""

    def evil_provider(self):
        def create(**request):
            self.provider.sessions.append(request)
            return CheckoutSession("cs_test_1", "https://evil.example/")

        self.provider.create_checkout = create

    def test_checkout_refuses_non_stripe_url(self):
        self.evil_provider()

        with self.assertLogs("ventas.payments", "ERROR"):
            response = self.checkout()

        self.assertEqual(response.status_code, 502)
        self.assertNotIn("Location", response)
        self.assertNotIn("url", response.json())
        self.assertNotIn("evil.example", response.content.decode())
        self.assertEqual(self.gateway.attempt().status, "abandoned")

    def test_the_order_form_refuses_non_stripe_url(self):
        self.evil_provider()
        session = self.client.session
        session["tienda_cart"] = [
            {
                "product_id": self.pierna.pk,
                "mode": "weight",
                "amount": "1",
                "unit": "kg",
                "thickness_in": None,
                "note": None,
            }
        ]
        session.save()
        order = {
            "customer_name": "Ana López",
            "customer_phone": "444 123 4567",
            "delivery_type": "pickup",
            "delivery_address": "",
            "notes": "",
            "currency": "MXN",
        }

        with self.assertLogs("ventas.payments", "ERROR"):
            response = self.client.post(reverse("ventas:tienda_pedido"), order)

        self.assertNotEqual(response.status_code, 303)
        self.assertNotIn("Location", response)
        self.assertNotIn("evil.example", response.content.decode())
        self.assertFalse(PanelOrder.objects.exists())


class WebhookStockSplitTests(WebhookCase):
    """The double takes stock like `_order_stock_split` (20261128000001): only products that track
    stock or have a source; pieces counted by `stock_unit`; the rest from the source in kilos."""

    def test_an_untracked_product_at_zero_is_never_second_batch(self):
        Product.objects.filter(pk=self.pierna.pk).update(track_stock=False, stock=Decimal("0"))
        attempt = self.started()

        self.deliver(self.event(attempt))

        order = PanelOrder.objects.get()
        self.assertFalse(order.second_batch)
        self.assertEqual(order.shortfalls, [])
        self.assertFalse(StockMovement.objects.exists())

    def test_what_the_product_lacks_comes_from_its_source_in_kilos(self):
        source = Product.objects.create(
            category=self.pierna.category,
            name="Media res",
            price_per_kg=Decimal("150.00"),
            stock=Decimal("5.000"),
            track_stock=True,
        )
        Product.objects.filter(pk=self.pierna.pk).update(
            stock=Decimal("0.400"), source_product=source
        )
        attempt = self.started()

        self.deliver(self.event(attempt))

        order = PanelOrder.objects.get()
        self.assertFalse(order.second_batch)
        self.assertEqual(self.stock(), Decimal("0.000"))
        self.assertEqual(self.stock(source), Decimal("4.400"))
        taken = StockMovement.objects.get(product=source)
        self.assertEqual((taken.delta, taken.via_product_id), (Decimal("-0.600"), self.pierna.pk))


class MismatchVisibleTests(WebhookCase):
    """F1: a paid session that does not match (customer charged, no order) leaves a row in
    `checkout_mismatches` (20261128000001) and the panel home lists the open ones."""

    def test_a_mismatch_is_recorded_with_its_reason_and_the_payment_intent(self):
        from ventas.models import CheckoutMismatch

        attempt = self.started()

        self.deliver(self.event(attempt, amount_total=1))

        row = CheckoutMismatch.objects.get()
        self.assertEqual(row.reason, "amount")
        self.assertEqual((row.expected_amount_minor, row.paid_amount_minor), (30000, 1))
        self.assertEqual(row.payment_intent_id, "pi_test_1")
        self.assertIsNone(row.resolved_at)
        self.assertFalse(PanelOrder.objects.exists())

    def test_the_panel_home_lists_the_open_mismatches(self):
        from panel.tests import sign_in_as_panel_admin

        attempt = self.started()
        self.deliver(self.event(attempt, currency="usd"))
        sign_in_as_panel_admin(self.client)
        self.gateway.panel_kpis = mock.Mock(side_effect=GatewayError("not_authenticated"))

        response = self.client.get(reverse("panel:inicio"))

        alerts = response.context["payment_alerts"]
        self.assertEqual(
            [(a.reason, a.payment_intent_id) for a in alerts], [("currency", "pi_test_1")]
        )

    def test_the_logged_line_carries_no_customer_data(self):
        attempt = self.started()
        with self.assertLogs("ventas.payments", "INFO") as logs:
            self.deliver(self.event(attempt, amount_total=1))

        logged = "\n".join(logs.output)
        for private in ("Ana", "444 123 4567", "pi_test_1", "amount_total"):
            self.assertNotIn(private, logged)
