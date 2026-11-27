"""T9: card payment with Stripe Checkout and a signed, idempotent webhook (docs/contratos/
pagos-y-entrega.md §2).

No test reaches the network: the provider is a double of the port (`ventas.payments.gateway`)
and the database functions (`create_order_checkout`, `reserve_order_stock`, `set_order_status`)
are a double of `ventas.services`. Signatures are real HMACs made here with a test secret.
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

from ventas.models import OrderPayment, PanelOrder, PaymentEvent, ShopSettings
from ventas.payments import gateway as stripe_gateway
from ventas.payments import signature
from ventas.payments.gateway import CheckoutSession, PaymentProviderError
from ventas.services import GatewayError
from ventas.tests.payment_doors import PaymentDoors
from ventas.tests.test_checkout_total import StubGateway, make_catalogue

WEBHOOK_SECRET = "whsec_only_for_tests"
SECRET_KEY = "sk_test_only_for_tests"
TRANSITIONS = {
    "pending": ("confirmed", "cancelled"),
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

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.created = []
        self.reserved = []
        self.moves = []
        self.confirm_calls = []
        self.fail = {}

    def set_order_status(self, order_id, status, actor=None):
        if status == "confirmed" and "confirm" in self.fail:
            raise self.fail["confirm"]
        row = PanelOrder.objects.get(pk=order_id)
        if status not in TRANSITIONS.get(row.status, ()):
            raise GatewayError("invalid_transition")
        self.moves.append((order_id, status, actor))
        row.status = status
        models.Model.save(row, update_fields=["status"])
        return status


class FakeProvider:
    def __init__(self):
        self.sessions = []
        self.refunds = []
        self.expired = []
        self.status = {}
        self.details = {}  # what Stripe adds to a session it reports (payment_status, amount...)
        self.refused = set()  # sessions Stripe refuses to expire AND to read back (HTTP 400)
        self.calls = []  # every call that reaches Stripe, in order
        self.fail = None

    def create_checkout(self, **request):
        if self.fail:
            raise self.fail
        self.sessions.append(request)
        session_id = f"cs_test_{len(self.sessions)}"
        return CheckoutSession(session_id, f"https://checkout.stripe.com/c/pay/{session_id}")

    def refund(self, payment_intent_id, idempotency_key):
        self.calls.append(("refund", payment_intent_id))
        self.refunds.append((payment_intent_id, idempotency_key))

    # The sessions as Stripe sees them: "open" until expired here, unless a test says otherwise.
    def expire_checkout(self, session_id):
        self.calls.append(("expire", session_id))
        self.expired.append(session_id)
        if session_id in self.refused or self.status.get(session_id, "open") != "open":
            raise PaymentProviderError("http 400", status=400)
        self.status[session_id] = "expired"
        return {"id": session_id, "status": "expired"}

    def retrieve_checkout(self, session_id):
        self.calls.append(("retrieve", session_id))
        if session_id in self.refused:
            raise PaymentProviderError("http 400", status=400)
        return {
            "id": session_id,
            "status": self.status.get(session_id, "open"),
            **self.details.get(session_id, {}),
        }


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

    def paid_order(self):
        response = self.checkout()
        self.assertEqual(response.status_code, 200, response.content)
        return OrderPayment.objects.order_by("-pk").first()


class CheckoutTests(PaymentCase):
    def test_it_answers_the_url_of_checkout_and_never_redirects(self):
        response = self.checkout()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"url": "https://checkout.stripe.com/c/pay/cs_test_1"})

    def test_the_order_is_born_pending_with_the_server_total(self):
        self.checkout()

        order = PanelOrder.objects.get()
        self.assertEqual(order.status, "pending")
        self.assertEqual(order.total_mxn, Decimal("300.00"))
        self.assertEqual(order.payment_method, "tarjeta")
        created = self.gateway.created[0]
        self.assertEqual(created["channel"], "web")
        self.assertEqual(created["provider"], "stripe")
        self.assertIsNone(created["user_id"])
        self.assertEqual(
            created["lines"],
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

    def test_the_session_lasts_at_least_30_minutes_and_the_reservation_follows_it(self):
        # Eduardo (J1): "`expires_at` va entre 30 minutos y 24 horas desde que se crea la
        # sesión. Usa 30 minutos y alinea la reserva de stock con ese mismo plazo."
        created = self.created_at_the_provider()

        self.checkout()

        sent = self.provider.sessions[0]["expires_at"]
        self.assertGreaterEqual(sent, created[0] + timedelta(minutes=30))
        self.assertLess(sent, created[0] + timedelta(minutes=35))
        self.assertEqual(sent.microsecond, 0, "a whole second, never truncated below 30 min")
        order_id, reserved_until = self.gateway.reserved[-1]
        self.assertEqual(order_id, PanelOrder.objects.get().pk)
        self.assertEqual(reserved_until, sent)
        self.assertEqual(OrderPayment.objects.get().expires_at, sent)

    def test_the_stock_is_reserved_until_the_session_expires(self):
        ShopSettings.objects.create(checkout_minutes=45)
        created = self.created_at_the_provider()

        self.checkout()

        sent = self.provider.sessions[0]["expires_at"]
        self.assertGreaterEqual(sent, created[0] + timedelta(minutes=45))
        self.assertLess(sent, created[0] + timedelta(minutes=50))
        self.assertEqual(self.gateway.reserved[-1], (PanelOrder.objects.get().pk, sent))

    def test_the_longest_session_stays_within_24_hours_of_its_creation(self):
        ShopSettings.objects.create(checkout_minutes=1440)
        before = timezone.now()

        self.checkout()

        sent = self.provider.sessions[0]["expires_at"]
        self.assertLessEqual(sent, before + timedelta(hours=24))
        self.assertGreater(sent, before + timedelta(hours=23, minutes=59))
        self.assertEqual(self.gateway.reserved[-1][1], sent)

    def test_the_session_carries_the_order_the_lines_and_the_idempotency(self):
        self.checkout()

        order = PanelOrder.objects.get()
        session = self.provider.sessions[0]
        self.assertEqual(session["order_id"], order.pk)
        self.assertEqual(session["currency"], "mxn")
        self.assertEqual(sum(amount for _, amount in session["line_items"]), 30000)
        self.assertEqual(
            session["success_url"].split("?")[0], "http://store.test/pedido/confirmado/"
        )
        self.assertEqual(session["cancel_url"], "http://store.test/carrito/")
        payment = OrderPayment.objects.get()
        self.assertEqual(payment.status, "open")
        self.assertEqual(payment.amount_minor, 30000)
        self.assertEqual(payment.currency, "mxn")
        self.assertEqual(payment.session_id, "cs_test_1")
        self.assertEqual(self.client.session["tienda_ultimo_pedido"], str(order.pk))

    def test_the_delivery_fee_is_a_line_of_its_own(self):
        from ventas.models import DeliveryZone

        zone = DeliveryZone.objects.create(
            name="Centro", from_km=Decimal("0"), to_km=Decimal("5"), fee=Decimal("50.00")
        )
        body = self.body(delivery={"type": "delivery", "zone_id": zone.pk, "address": "Calle 1"})

        self.checkout(body)

        amounts = [amount for _, amount in self.provider.sessions[0]["line_items"]]
        self.assertEqual(amounts, [30000, 5000])
        self.assertEqual(OrderPayment.objects.get().amount_minor, 35000)

    def test_without_stock_there_is_no_session_and_nothing_is_left(self):
        self.gateway.fail["reserve_order_stock"] = GatewayError("insufficient_stock")

        response = self.checkout()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "insufficient_stock")
        self.assertEqual(self.provider.sessions, [])
        self.assertFalse(OrderPayment.objects.exists())
        self.assertFalse(PanelOrder.objects.exists())

    def test_a_quote_that_is_not_payable_creates_nothing(self):
        body = self.body(items=[{"product_id": self.pierna.pk, "mode": "weight", "grams": 20_000}])

        response = self.checkout(body)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "insufficient_stock")
        self.assertEqual(self.gateway.created, [])

    def test_a_failing_provider_cancels_the_order_and_answers_502(self):
        self.provider.fail = PaymentProviderError("timeout")

        response = self.checkout()

        self.assertEqual(response.status_code, 502)
        order = PanelOrder.objects.get()
        self.assertEqual(order.status, "cancelled")
        self.assertEqual(self.gateway.abandoned, [order.pk])
        self.assertEqual(self.gateway.moves, [(order.pk, "cancelled", "checkout")])
        payment = OrderPayment.objects.get()
        self.assertIsNone(payment.session_id)
        self.assertEqual(payment.status, "expired")

    def test_a_guest_needs_a_name_and_a_phone(self):
        for customer in ({}, {"name": "Ana", "phone": "12"}, {"name": "", "phone": "4441234567"}):
            with self.subTest(customer=customer):
                response = self.checkout(self.body(customer=customer))
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.gateway.created, [])

    def test_csrf_is_required(self):
        response = self.checkout(client=Client(enforce_csrf_checks=True))

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.gateway.created, [])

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
        self.assertEqual(self.gateway.created, [])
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
            "wrong secret": sign(self.PAYLOAD, secret="whsec_other"),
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
    def event(self, payment, event_id="evt_1", kind="checkout.session.completed", **session):
        data = {
            "id": session.pop("id", payment.session_id),
            "object": "checkout.session",
            "payment_status": "paid",
            "amount_total": payment.amount_minor,
            "currency": payment.currency,
            "client_reference_id": str(payment.order_id),
            "metadata": {"order_id": str(payment.order_id)},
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

    def order(self, payment):
        return PanelOrder.objects.get(pk=payment.order_id)


class WebhookSecurityTests(WebhookCase):
    def test_a_bad_signature_is_400_and_changes_nothing(self):
        payment = self.paid_order()

        response = self.deliver(self.event(payment), header="t=1,v1=00")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.order(payment).status, "pending")
        self.assertFalse(PaymentEvent.objects.exists())

    def test_it_needs_no_csrf_token_but_only_post(self):
        payment = self.paid_order()
        self.assertEqual(self.deliver(self.event(payment)).status_code, 200)
        self.assertEqual(self.client.get(reverse("checkout:stripe_webhook")).status_code, 405)

    def test_without_the_webhook_secret_nothing_is_processed(self):
        payment = self.paid_order()
        with override_settings(STRIPE_WEBHOOK_SECRET=""), self.assertLogs("ventas.payments"):
            response = self.deliver(self.event(payment))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.order(payment).status, "pending")

    def test_a_huge_body_is_413(self):
        raw = b" " * (65 * 1024)
        self.assertEqual(self.deliver(None, raw=raw).status_code, 413)


class WebhookConfirmTests(WebhookCase):
    def test_a_paid_session_confirms_the_order_once(self):
        payment = self.paid_order()

        response = self.deliver(self.event(payment))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.order(payment).status, "confirmed")
        self.assertEqual(self.gateway.moves, [(payment.order_id, "confirmed", "stripe")])
        payment.refresh_from_db()
        self.assertEqual(payment.status, "paid")
        self.assertEqual(payment.payment_intent_id, "pi_test_1")
        self.assertIsNotNone(payment.paid_at)
        self.assertTrue(PaymentEvent.objects.filter(event_id="evt_1").exists())

    def test_the_same_event_twice_confirms_once(self):
        payment = self.paid_order()

        self.deliver(self.event(payment))
        response = self.deliver(self.event(payment))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.gateway.moves), 1)
        self.assertEqual(PaymentEvent.objects.count(), 1)

    def test_another_event_of_a_confirmed_session_changes_nothing(self):
        payment = self.paid_order()
        self.deliver(self.event(payment))

        response = self.deliver(self.event(payment, event_id="evt_2"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.gateway.moves), 1)
        self.assertEqual(self.provider.refunds, [])

    def test_the_decision_is_one_call_to_the_locking_door(self):
        # The row lock (FOR UPDATE on the payment and the order) and the deduction live in
        # confirm_order_payment; its concurrency is proven by the pgTAP file of the migration.
        payment = self.paid_order()

        self.deliver(self.event(payment))

        self.assertEqual(
            self.gateway.confirm_calls,
            [("evt_1", "cs_test_1", payment.order_id, payment.amount_minor, "mxn", "pi_test_1")],
        )

    def test_a_different_amount_or_currency_is_a_mismatch(self):
        for field, value in (
            ("amount_total", 1),
            ("currency", "usd"),
            ("client_reference_id", "x"),
        ):
            with self.subTest(field=field):
                payment = self.paid_order()
                event = self.event(payment, event_id=f"evt_{field}", **{field: value})

                response = self.deliver(event)

                self.assertEqual(response.status_code, 200)
                self.assertEqual(self.order(payment).status, "pending")
                payment.refresh_from_db()
                self.assertEqual(payment.status, "mismatch")
        self.assertEqual(self.gateway.moves, [])

    def test_an_unpaid_session_completed_changes_nothing(self):
        payment = self.paid_order()

        self.deliver(self.event(payment, payment_status="unpaid"))

        self.assertEqual(self.order(payment).status, "pending")


class WebhookNoStockTests(WebhookCase):
    def test_a_payment_without_stock_cancels_and_asks_a_refund(self):
        payment = self.paid_order()
        self.gateway.fail["confirm"] = GatewayError("insufficient_stock")

        response = self.deliver(self.event(payment))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.order(payment).status, "cancelled")
        payment.refresh_from_db()
        self.assertEqual(payment.status, "refunded")
        self.assertEqual(self.provider.refunds, [("pi_test_1", "refund-pi_test_1")])

    def test_a_payment_of_an_expired_order_is_refunded(self):
        payment = self.paid_order()
        self.deliver(self.event(payment, event_id="evt_exp", kind="checkout.session.expired"))

        response = self.deliver(self.event(payment, event_id="evt_late"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.order(payment).status, "cancelled")
        payment.refresh_from_db()
        # confirm_order_payment answers refund_pending (§10.1); refunded once the refund is sent.
        self.assertEqual(payment.status, "refunded")
        self.assertEqual(payment.payment_intent_id, "pi_test_1")
        self.assertEqual(self.provider.refunds, [("pi_test_1", "refund-pi_test_1")])

    def test_a_late_payment_with_another_amount_is_a_mismatch_without_refund(self):
        payment = self.paid_order()
        self.deliver(self.event(payment, event_id="evt_exp", kind="checkout.session.expired"))

        self.deliver(self.event(payment, event_id="evt_late", amount_total=1))

        payment.refresh_from_db()
        self.assertEqual(payment.status, "mismatch")
        self.assertEqual(self.provider.refunds, [])

    def test_a_failed_refund_stays_pending_for_the_sweep(self):
        payment = self.paid_order()
        self.gateway.fail["confirm"] = GatewayError("insufficient_stock")
        self.provider.refund = mock.Mock(side_effect=PaymentProviderError("down"))

        with self.assertLogs("ventas.payments", "ERROR"):
            response = self.deliver(self.event(payment))

        self.assertEqual(response.status_code, 200)
        payment.refresh_from_db()
        self.assertEqual(payment.status, "refund_pending")


class WebhookExpiryTests(WebhookCase):
    def test_an_expired_session_cancels_the_pending_order(self):
        payment = self.paid_order()

        response = self.deliver(self.event(payment, kind="checkout.session.expired"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.order(payment).status, "cancelled")
        self.assertEqual(self.gateway.moves, [(payment.order_id, "cancelled", "stripe")])
        payment.refresh_from_db()
        self.assertEqual(payment.status, "expired")

    def test_an_unknown_event_type_is_200_without_effect(self):
        payment = self.paid_order()

        response = self.deliver(self.event(payment, kind="charge.succeeded"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.gateway.moves, [])
        self.assertFalse(PaymentEvent.objects.exists())

    def test_a_session_nobody_created_is_200_without_effect(self):
        payment = self.paid_order()

        response = self.deliver(self.event(payment, id="cs_unknown"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.gateway.moves, [])


class StripeGatewayTests(TestCase):
    """The adapter speaks to the Stripe API over HTTPS with the standard library (no SDK)."""

    def response(self, body):
        answer = mock.MagicMock()
        answer.__enter__.return_value = io.BytesIO(json.dumps(body).encode())
        return answer

    def test_create_checkout_sends_the_contract_fields(self):
        order_id = uuid.uuid4()
        expires_at = timezone.now() + timedelta(minutes=30)
        adapter = stripe_gateway.StripeGateway(SECRET_KEY)
        answer = self.response({"id": "cs_test_9", "url": "https://checkout.stripe.com/x"})
        with mock.patch("urllib.request.urlopen", return_value=answer) as urlopen:
            session = adapter.create_checkout(
                order_id=order_id,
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
        self.assertEqual(request.get_header("Idempotency-key"), f"checkout-{order_id}")
        self.assertEqual(urlopen.call_args.kwargs["timeout"], stripe_gateway.TIMEOUT_SECONDS)
        from urllib.parse import parse_qs

        form = parse_qs(request.data.decode())
        self.assertEqual(form["mode"], ["payment"])
        self.assertEqual(form["payment_method_types[0]"], ["card"])
        self.assertEqual(form["client_reference_id"], [str(order_id)])
        self.assertEqual(form["metadata[order_id]"], [str(order_id)])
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
                order_id=uuid.uuid4(),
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
