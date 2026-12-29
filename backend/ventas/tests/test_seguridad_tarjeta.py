"""Security of the card-money path: lost refund answers, pieces without a size, invited sessions,
atomic refund webhook and a payment that is only offered when it can end in an order.

Same doubles as `test_payments`: no network, and the database functions are `PaymentDoors`.
"""

import json
import re
import socket
import urllib.error
import uuid
from decimal import Decimal
from unittest import mock

from django.core.cache import cache
from django.db import models
from django.test import Client, override_settings
from django.urls import get_resolver, resolve, reverse

from inventory.models import Product, StoreCutSpec
from panel.access import OPEN_TO_INVITES
from panel.models import ReviewInvite
from panel.tests import insert_profile, routes
from ventas.models import OrderPayment, OrderRefund, PanelOrder, PaymentEvent
from ventas.payments.gateway import PaymentProviderError, StripeGateway
from ventas.services import GatewayError, GatewayUnavailable
from ventas.tests.support import SalesTestCase, messages_of
from ventas.tests.test_payments import (
    SECRET_KEY,
    WEBHOOK_SECRET,
    FakeProvider,
    RefundSetupMixin,
    WebhookCase,
)

UNREACHABLE = PaymentProviderError("unreachable")
SERVER_ERROR = PaymentProviderError("http 500", status=500)
REFUSED = PaymentProviderError("http 400", status=400, code="charge_already_refunded")
BUSY = PaymentProviderError("http 409", status=409, code="idempotency_key_in_use")
LIMITED = PaymentProviderError("http 429", status=429, code="rate_limit")
DONE = {"id": "re_1", "status": "succeeded"}
IN_PROCESS = "Reembolso en proceso en Stripe. Va a la misma tarjeta."


def refund_event(event_id="evt_refund_1", status="succeeded"):
    obj = {"id": "re_1", "status": status, "metadata": {"refund_id": "1"}}
    return {"id": event_id, "type": "refund.updated", "data": {"object": obj}}


def forget_refunds():
    """Start the next case with nothing reserved (the mirror model refuses a plain delete)."""
    for row in OrderRefund.objects.all():
        models.Model.delete(row)


class LostRefundAnswerTests(RefundSetupMixin, WebhookCase):
    """F1: only a definite refusal of the provider is a failed refund."""

    def answers(self, *answers):
        self.provider.refund = mock.Mock(side_effect=list(answers))

    def keys(self):
        return [call.args[1] for call in self.provider.refund.call_args_list]

    def test_a_lost_answer_is_asked_again_with_the_same_key(self):
        self.answers(UNREACHABLE, DONE)

        self.refund()

        self.assertEqual(self.keys(), ["refund-1", "refund-1"])
        self.assertEqual(OrderRefund.objects.get().status, "succeeded")
        self.assertEqual(PanelOrder.objects.get().status, "cancelled")

    def test_a_result_still_unknown_stays_requested_and_the_webhook_settles_it(self):
        for first, second in ((UNREACHABLE, UNREACHABLE), (SERVER_ERROR, SERVER_ERROR)):
            with self.subTest(error=str(first)):
                forget_refunds()
                self.answers(first, second)

                response = self.refund()

                self.assertIn(IN_PROCESS, [text for _, text in messages_of(response)])
                self.assertEqual(len(self.keys()), 2)
                self.assertEqual(OrderRefund.objects.get().status, "requested")
                self.assertEqual(self.gateway.refund_results, [])
                self.assertEqual(PanelOrder.objects.get().status, "confirmed")

        row = OrderRefund.objects.get()
        event = refund_event()
        event["data"]["object"]["metadata"]["refund_id"] = str(row.pk)
        self.assertEqual(self.deliver(event).status_code, 200)
        self.assertEqual(OrderRefund.objects.get().status, "succeeded")
        self.assertEqual(PanelOrder.objects.get().status, "cancelled")

    def test_a_replay_that_says_nothing_about_the_first_call_leaves_it_requested(self):
        for second in (BUSY, LIMITED):
            with self.subTest(error=str(second)):
                forget_refunds()
                self.answers(UNREACHABLE, second)

                self.refund()

                self.assertEqual(OrderRefund.objects.get().status, "requested")

    def test_an_answer_that_says_nothing_final_leaves_it_requested(self):
        for answer in ([], {}, {"id": "re_1"}, {"id": "re_1", "status": "requires_action"}):
            with self.subTest(answer=answer):
                forget_refunds()
                self.answers(answer)

                self.refund()

                self.assertEqual(OrderRefund.objects.get().status, "requested")

    def test_a_definite_refusal_is_failed_and_asked_once(self):
        self.answers(REFUSED)

        self.refund()

        self.assertEqual(len(self.keys()), 1)
        self.assertEqual(OrderRefund.objects.get().status, "failed")

    def test_a_definite_refusal_of_the_replay_is_failed(self):
        self.answers(UNREACHABLE, REFUSED)

        self.refund()

        self.assertEqual(OrderRefund.objects.get().status, "failed")
        self.assertEqual(PanelOrder.objects.get().status, "confirmed")

    def test_a_request_that_never_left_is_failed_so_it_can_be_asked_again(self):
        self.answers(PaymentProviderError("unreachable", never_sent=True))

        self.refund()

        self.assertEqual(len(self.keys()), 1)
        self.assertEqual(OrderRefund.objects.get().status, "failed")

    def test_no_connection_on_the_replay_says_nothing_about_the_first_call(self):
        self.answers(UNREACHABLE, PaymentProviderError("unreachable", never_sent=True))

        self.refund()

        self.assertEqual(OrderRefund.objects.get().status, "requested")

    def test_only_a_request_without_connection_never_left(self):
        for reason, never_sent in (
            (socket.gaierror(), True),
            (ConnectionRefusedError(), True),
            (TimeoutError(), False),
            (ConnectionResetError(), False),
        ):
            with (
                self.subTest(reason=type(reason).__name__),
                mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError(reason)),
                self.assertLogs("ventas.payments", "ERROR"),
                self.assertRaises(PaymentProviderError) as raised,
            ):
                StripeGateway(SECRET_KEY).refund("pi_1", "refund-1", 100, refund_id=1)
            self.assertIs(raised.exception.never_sent, never_sent)


class RefundWebhookAtomicTests(RefundSetupMixin, WebhookCase):
    """F4: the event, its result and the cancellation are stored together or not at all."""

    def setUp(self):
        super().setUp()
        self.provider.refund = mock.Mock(return_value={"id": "re_1", "status": "pending"})
        self.refund()

    def test_a_database_failure_forgets_the_event_and_the_retry_applies_it(self):
        for door in ("record_refund_result", "set_order_status"):
            with self.subTest(door=door):
                real = getattr(self.gateway, door)
                down = mock.Mock(side_effect=GatewayUnavailable())
                setattr(self.gateway, door, down)
                with self.assertLogs("ventas.payments", "ERROR"):
                    self.assertEqual(self.deliver(refund_event()).status_code, 500)
                setattr(self.gateway, door, real)

                self.assertFalse(PaymentEvent.objects.filter(pk="evt_refund_1").exists())
                self.assertEqual(OrderRefund.objects.get().status, "requested")
                self.assertEqual(OrderPayment.objects.get().status, "paid")

        self.assertEqual(self.deliver(refund_event()).status_code, 200)
        self.assertEqual(OrderRefund.objects.get().status, "succeeded")
        self.assertEqual(PanelOrder.objects.get().status, "cancelled")

    def test_the_event_that_announces_a_refund_settles_it(self):
        """An instant refund may send `refund.created` and nothing else."""
        self.assertEqual(self.deliver(refund_event() | {"type": "refund.created"}).status_code, 200)

        self.assertEqual(OrderRefund.objects.get().status, "succeeded")
        self.assertEqual(PanelOrder.objects.get().status, "cancelled")

    def test_the_event_of_a_failed_refund_settles_it(self):
        event = refund_event(status="failed") | {"type": "refund.failed"}
        self.assertEqual(self.deliver(event).status_code, 200)

        self.assertEqual(OrderRefund.objects.get().status, "failed")
        self.assertEqual(PanelOrder.objects.get().status, "confirmed")

    def test_the_order_the_panel_cancelled_at_the_same_time_is_not_an_error(self):
        self.gateway.set_order_status = mock.Mock(side_effect=GatewayError("invalid_transition"))
        with mock.patch("ventas.payments.refund._is_cancelled", return_value=True):
            self.assertEqual(self.deliver(refund_event()).status_code, 200)

        self.assertEqual(OrderRefund.objects.get().status, "succeeded")


class WebhookSecretTests(WebhookCase):
    """F7: without the webhook secret no order would ever be born, so nobody is sent to pay."""

    def test_the_json_checkout_is_off(self):
        with override_settings(STRIPE_WEBHOOK_SECRET=""), self.assertLogs("ventas.payments"):
            response = self.checkout()

        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.gateway.opened, [])
        self.assertEqual(self.provider.calls, [])


class CardStoreCase(SalesTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.provider = FakeProvider()
        patcher = mock.patch("ventas.payments.gateway.get_provider", return_value=self.provider)
        patcher.start()
        self.addCleanup(patcher.stop)

    def pay(self, thickness=None, quantity=4):
        line = {"product_id": self.store["bistec"].pk, "mode": "pieces", "quantity": quantity}
        if thickness is not None:
            line["thickness_in"] = thickness
        body = {
            "currency": "MXN",
            "customer": {"name": "Ana López", "phone": "444 123 4567"},
            "delivery": {"type": "pickup"},
            "items": [line],
        }
        return Client().post(
            reverse("checkout:pagos_checkout"), json.dumps(body), content_type="application/json"
        )

    def pay_the_bag(self, thickness=""):
        shopper = Client()
        shopper.post(
            reverse("ventas:tienda_agregar", args=[self.store["bistec"].pk]),
            {"mode": "pieces", "amount": "4", "thickness_in": thickness},
        )
        return shopper.post(
            reverse("ventas:tienda_pedido"),
            {
                "customer_name": "Ana López",
                "customer_phone": "444 123 4567",
                "delivery_type": "pickup",
                "currency": "MXN",
            },
        )


@override_settings(
    ROOT_URLCONF="ventas.tests.urls_payments",
    STRIPE_SECRET_KEY=SECRET_KEY,
    STRIPE_WEBHOOK_SECRET=WEBHOOK_SECRET,
)
class PiecesWithoutASizeTests(CardStoreCase):
    """F2: pieces of a cut sold per kilo are charged what the store quotes for them."""

    def charged(self):
        (attempt,) = self.gateway.attempts.values()
        (line,) = attempt.lines
        return line["unit_price"], line["line_total_mxn"], attempt.amount_minor

    def test_the_json_checkout_charges_the_estimate(self):
        response = self.pay()

        self.assertEqual(response.status_code, 200, response.content)
        # 4 pieces of 150 g at $200 a kilo.
        self.assertEqual(self.charged(), ("200.00", "120.00", 12000))

    def test_the_bag_of_the_store_charges_the_estimate(self):
        response = self.pay_the_bag()

        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.charged(), ("200.00", "120.00", 12000))

    def test_a_cut_with_no_range_takes_from_half_an_inch_to_three(self):
        for thickness in ("0.01", "0.49", "3.01"):
            with self.subTest(thickness=thickness):
                response = self.pay(thickness, quantity=100)

                self.assertEqual(response.status_code, 400, response.content)
                self.assertEqual(response.json()["code"], "invalid_amount")
        self.assertEqual(self.gateway.opened, [])
        for thickness in ("0.50", "3.00"):
            with self.subTest(thickness=thickness):
                self.assertEqual(self.pay(thickness).status_code, 200)

    def test_a_cut_with_its_own_range_keeps_it(self):
        StoreCutSpec.objects.create(
            product=self.store["bistec"],
            avg_piece_weight_kg=Decimal("0.150"),
            thickness_min_in=Decimal("0.25"),
            thickness_max_in=Decimal("4.00"),
        )

        for thickness in ("0.25", "4.00"):
            with self.subTest(thickness=thickness):
                self.assertEqual(self.pay(thickness, quantity=20).status_code, 200)

    @override_settings(STRIPE_WEBHOOK_SECRET="")
    def test_the_bag_does_not_open_a_payment_without_the_webhook_secret(self):
        with self.assertLogs("ventas.payments"):
            response = self.pay_the_bag()

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "El pago con tarjeta no está disponible por ahora. Inténtalo más tarde.",
            [text for _, text in messages_of(response)],
        )
        self.assertEqual(self.gateway.opened, [])


@override_settings(REVIEW_INVITES_ENABLED=True)
class InvitedSessionTests(RefundSetupMixin, WebhookCase):
    """F3: a review invite looks at the panel; it changes nothing in the store."""

    def setUp(self):
        super().setUp()
        admin = uuid.uuid4()
        insert_profile(admin, "admin")
        _, token = ReviewInvite.issue(label="Revisor", supabase_user_id=admin, days=7)
        self.guest = Client()
        response = self.guest.post(reverse("panel:invitado", kwargs={"token": token}))
        self.assertEqual(response.status_code, 302)
        self.moved = []
        for name in (
            "adjust_loyalty_points",
            "set_loyalty_settings",
            "save_loyalty_tier",
            "delete_loyalty_tier",
        ):
            setattr(self.gateway, name, lambda *args, name=name: self.moved.append(name) or 1)

    def doors(self):
        user = str(uuid.uuid4())
        return {
            "panel:lealtad_puntos": {"user_id": user, "points": "50", "note": "regalo"},
            "panel:lealtad_ajustes": {"point_value_mxn": "100", "min_order_mxn": "0"},
            "panel:lealtad_nivel": {"name": "Oro", "min_spend_mxn": "1", "earn_pct": "50"},
            "panel:lealtad_nivel_borrar": {"tier_id": "1", "id": "1"},
        }

    def test_the_guest_cannot_charge_nor_move_an_order(self):
        before = list(PanelOrder.objects.order_by("pk").values_list("pk", "status"))
        doors = [reverse(f"ventas:{name}") for name in ("caja_cobrar", "procesar")]
        doors += [reverse("orders:validar_codigo"), reverse("orders:mover", args=[before[0][0]])]

        for door in doors:
            with self.subTest(door=door):
                response = self.guest.post(door, {"status": "preparing"})

                self.assertContains(response, "invitado", status_code=403)
        after = list(PanelOrder.objects.order_by("pk").values_list("pk", "status"))
        self.assertEqual(after, before)

    def test_the_guest_cannot_refund_a_card(self):
        response = self.refund(client=self.guest)

        self.assertContains(response, "invitado", status_code=403)
        self.assertEqual(self.provider.refunds, [])
        self.assertFalse(OrderRefund.objects.exists())
        self.assertEqual(PanelOrder.objects.get().status, "confirmed")

    def test_the_guest_cannot_move_points_or_change_the_plan(self):
        for name, data in self.doors().items():
            with self.subTest(door=name):
                response = self.guest.post(reverse(name), data)

                self.assertContains(response, "invitado", status_code=403)
        self.assertEqual(self.moved, [])

    def test_every_door_of_the_panel_that_changes_something_is_closed_to_the_guest(self):
        sample = {"int": "1", "uuid": str(uuid.uuid4()), "str": "x", "slug": "x"}
        closed = 0
        for path, callback in routes(get_resolver().url_patterns):
            if not getattr(callback, "panel_admin_required", False):
                continue
            url = "/" + re.sub(r"<(\w+):\w+>", lambda found: sample[found.group(1)], path)
            if resolve(url).view_name in OPEN_TO_INVITES:
                continue
            with self.subTest(route=path):
                self.assertContains(self.guest.post(url), "invitado", status_code=403)
            closed += 1
        # A walk that found almost nothing would pass for the wrong reason.
        self.assertGreater(closed, 40)

    def test_what_only_asks_stays_open_to_the_guest(self):
        for name in sorted(OPEN_TO_INVITES):
            with self.subTest(door=name):
                self.assertNotEqual(self.guest.post(reverse(name)).status_code, 403)

    def test_the_guest_cannot_change_the_catalogue_through_the_api(self):
        product = Product.objects.filter(is_active=True).first()
        one = f"/api/v1/productos/{product.pk}/"
        before = Product.objects.count()

        for method, url in (
            ("post", "/api/v1/productos/"),
            ("put", one),
            ("patch", one),
            ("delete", one),
        ):
            with self.subTest(method=method):
                answer = getattr(self.guest, method)(
                    url, '{"precio_lista": "1.00"}', content_type="application/json"
                )
                self.assertEqual(answer.status_code, 403)
        self.assertEqual(Product.objects.count(), before)
        product.refresh_from_db()
        self.assertTrue(product.is_active)

    def test_the_guest_still_looks_at_the_panel(self):
        self.assertEqual(self.guest.get(reverse("panel:clientes")).status_code, 200)

    @override_settings(SETTINGS_MODULE="config.settings_preview")
    def test_in_the_example_preview_the_invite_tries_everything(self):
        response = self.refund(client=self.guest)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(self.provider.refunds), 1)
        self.assertNotEqual(
            self.guest.post(
                reverse("panel:lealtad_puntos"), self.doors()["panel:lealtad_puntos"]
            ).status_code,
            403,
        )
        self.assertEqual(self.moved, ["adjust_loyalty_points"])
