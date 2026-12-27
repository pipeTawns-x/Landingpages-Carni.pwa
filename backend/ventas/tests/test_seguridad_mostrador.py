"""Money paths of the counter: one sale per ticket, points only for paid orders, no delivery while
a refund is under way, and the plain form asking to look at a ticket out of the ordinary."""

import uuid
from decimal import Decimal
from unittest import mock

from django.core.cache import cache
from django.db import models
from django.urls import reverse

from order_manager.models import Order
from ventas import cart, services
from ventas.models import (
    ChargeKey,
    LoyaltyMovement,
    PanelOrder,
    PhonePoints,
    ShopSettings,
)
from ventas.puntos_telefono import claim_phone_points
from ventas.tests.support import SalesTestCase, messages_of
from ventas.tests.test_mostrador_caja import ORDER, PHONE, post_json
from ventas.tests.test_payments import RefundSetupMixin, WebhookCase
from ventas.tests.test_puntos_telefono import seed_program

ACCOUNT = uuid.UUID("22222222-2222-2222-2222-222222222222")


class CounterCase(SalesTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()

    def line(self, amount="500", unit="g"):
        return {
            "product_id": self.store["bistec"].pk,
            "mode": "weight",
            "amount": amount,
            "unit": unit,
            "thickness_in": None,
            "note": "",
        }

    def charge(self, amount="500", unit="g", **changes):
        body = {**ORDER, "customer_name": "Ana", "lines": [self.line(amount, unit)], **changes}
        return post_json(self.client, "ventas:caja_cobrar", body)

    def fill(self, amount="500", unit="g"):
        self.client.post(
            reverse("ventas:carrito_agregar", args=[self.store["bistec"].pk]),
            {"mode": "weight", "amount": amount, "unit": unit},
        )
        self.client.cookies.pop("messages", None)

    def by_form(self, **changes):
        return self.client.post(
            reverse("ventas:procesar"), {**ORDER, "customer_name": "Ana", **changes}
        )

    def move(self, order_id, status):
        return self.client.post(reverse("orders:mover", args=[order_id]), {"status": status})


class OneKeyPerTicketTests(CounterCase):
    def setUp(self):
        super().setUp()
        seed_program()
        self.key = str(uuid.uuid4())

    def sell(self, **changes):
        return self.charge(
            **{"sale_key": self.key, "customer_phone": PHONE, "wants_points": True, **changes}
        )

    def test_the_mark_of_a_ticket_cannot_be_made_without_the_secret_of_the_store(self):
        mark = services.ticket_fingerprint([self.line()], "mostrador", PHONE)

        with self.settings(SECRET_KEY="another-secret-only-for-this-test"):
            other = services.ticket_fingerprint([self.line()], "mostrador", PHONE)

        self.assertNotEqual(mark, other)

    def test_the_same_charge_twice_is_one_sale_and_the_same_answer(self):
        first, again = self.sell(), self.sell()

        self.assertEqual((first.status_code, again.status_code), (200, 200))
        self.assertEqual(again.json(), first.json())
        self.assertEqual((PanelOrder.objects.count(), PhonePoints.objects.count()), (1, 1))
        self.assertEqual((Order.objects.count(), len(self.gateway.moves)), (1, 1))

    def test_a_lost_answer_is_found_even_when_the_ticket_would_now_be_questioned(self):
        first = self.sell()
        ShopSettings.objects.create(max_line_weight_kg=Decimal("0.1"))
        self.gateway.errors["quote_cart"] = services.GatewayUnavailable()

        again = self.sell()

        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.json()["order_url"], first.json()["order_url"])

    def test_the_same_key_with_another_ticket_is_refused(self):
        self.sell()
        for changes in (
            {"amount": "600"},
            {"channel": "whatsapp"},
            {"customer_phone": "5551234567"},
        ):
            with self.subTest(changes):
                answer = self.sell(**changes)
                self.assertEqual(answer.status_code, 409)
                self.assertIn("otros productos", answer.json()["errors"]["lines"])
        self.assertEqual(PanelOrder.objects.count(), 1)

    def test_a_malformed_key_sells_nothing_and_a_missing_one_sells_as_before(self):
        for bad in ("abc", 7, ["x"], "0" * 500):
            with self.subTest(bad=bad):
                self.assertEqual(self.sell(sale_key=bad).status_code, 422)
        self.assertFalse(PanelOrder.objects.exists())

        self.assertEqual(self.charge().status_code, 200)
        self.assertEqual(self.charge().status_code, 200)
        self.assertEqual(PanelOrder.objects.count(), 2)

    def test_a_refused_sale_keeps_the_key_free_for_the_next_try(self):
        self.gateway.errors["set_order_status"] = services.GatewayError("insufficient_stock")
        self.assertEqual(self.sell().status_code, 422)
        self.assertFalse(ChargeKey.objects.exists())

        del self.gateway.errors["set_order_status"]
        self.assertEqual(self.sell().status_code, 200)
        self.assertEqual(ChargeKey.objects.get().order_id, PanelOrder.objects.latest("pk").pk)

    def test_a_twin_refused_because_the_first_took_the_stock_gets_the_answer_of_the_first(self):
        first = self.sell()
        row = ChargeKey.objects.get()
        real = ChargeKey.objects.filter
        seen = []

        def late(*args, **kwargs):
            # The twin looked before the first one committed: it finds nothing once.
            seen.append(1)
            return ChargeKey.objects.none() if len(seen) == 1 else real(*args, **kwargs)

        refused = mock.patch.object(
            ChargeKey.objects,
            "get_or_create",
            side_effect=services.GatewayError("insufficient_stock"),
        )
        with mock.patch.object(ChargeKey.objects, "filter", late), refused:
            again = self.sell()

        self.assertEqual(again.json()["order_url"], first.json()["order_url"])
        self.assertEqual(ChargeKey.objects.get(), row)

    def test_the_plain_form_keeps_its_key_with_the_cart(self):
        self.fill()
        session = self.client.session
        held = {k: v for k, v in session.items() if k.startswith("ventas_")}
        self.assertTrue(held.get("ventas_clave"))
        first = self.by_form()

        # The session could not be saved: the cart and its key come back.
        session = self.client.session
        session.update(held)
        session.save()
        again = self.by_form()

        self.assertEqual(again.url, first.url)
        self.assertEqual(PanelOrder.objects.count(), 1)
        self.assertNotIn("ventas_clave", self.client.session)

        self.fill()
        self.assertNotEqual(self.client.session["ventas_clave"], held["ventas_clave"])

    def test_the_plain_form_refuses_a_key_already_spent_on_another_ticket(self):
        self.fill()
        key = self.client.session["ventas_clave"]
        self.by_form()
        self.fill("900")
        session = self.client.session
        session["ventas_clave"] = key
        session.save()

        answer = self.by_form()

        self.assertContains(answer, "Revisa en Pedidos")
        self.assertEqual(PanelOrder.objects.count(), 1)


class PublicCartTests(CounterCase):
    def test_the_cart_of_the_store_holds_nothing_of_the_counter(self):
        session = {cart.TICKET_KEY: "clave", cart.PUBLIC_SESSION_KEY: [{"product_id": 1}]}
        slot = cart.PublicSlot(session)

        with self.assertRaises(KeyError):
            slot.get(cart.TICKET_KEY)

        cart.clear(slot)
        self.assertEqual(session, {cart.TICKET_KEY: "clave"})


class PlainFormLooksTwiceTests(CounterCase):
    def setUp(self):
        super().setUp()
        ShopSettings.objects.create(
            max_line_weight_kg=Decimal("30"), order_max_mxn=Decimal("20000")
        )

    def test_a_ticket_out_of_the_ordinary_waits_for_the_checkbox(self):
        self.fill("150", "kg")

        asked = self.by_form()

        self.assertContains(asked, "Lo normal es hasta 30 kg.")
        self.assertContains(asked, "Ya revisé el ticket")
        self.assertFalse(PanelOrder.objects.exists())

        self.by_form(reviewed="0")
        self.assertFalse(PanelOrder.objects.exists())

        charged = self.by_form(reviewed="on")
        self.assertEqual(messages_of(charged), [("success", "Venta cobrada.")])
        self.assertEqual(PanelOrder.objects.get().total_mxn, Decimal("30000.00"))

    def test_an_ordinary_ticket_asks_nothing_and_says_whether_it_was_paid(self):
        self.fill()
        self.assertEqual(
            messages_of(self.by_form(channel="whatsapp")),
            [("success", "Pedido guardado. Queda por cobrar.")],
        )


class Door:
    """`adjust_loyalty_points`, writing the ledger like the SQL function does."""

    def __init__(self):
        self.calls, self.down = [], False

    def __call__(self, user_id, points, note, staff_ref):
        if self.down:
            raise services.GatewayUnavailable()
        self.calls.append((user_id, points))
        models.Model.save(
            LoyaltyMovement(
                id=len(self.calls),
                user_id=user_id,
                points=points,
                reason="adjust",
                note=note,
                staff_ref=staff_ref,
            ),
            force_insert=True,
        )
        return points


class PointsOnlyWhenPaidTests(CounterCase):
    def setUp(self):
        super().setUp()
        seed_program()
        self.door = self.gateway.adjust_loyalty_points = Door()

    def sell(self, channel="whatsapp", account=False):
        extra = {"account_confirmed": True, "account_token": "signed"} if account else {}
        with mock.patch(
            "ventas.views.mostrador.confirmed_account",
            return_value=ACCOUNT if account else None,
        ):
            answer = self.charge(channel=channel, customer_phone=PHONE, wants_points=True, **extra)
        self.assertEqual(answer.json()["points"]["points"], 5)
        return PanelOrder.objects.latest("created_at")

    def state(self):
        return PhonePoints.objects.get().status

    def test_an_unpaid_order_waits_and_cannot_be_claimed(self):
        self.sell()
        self.assertEqual(self.state(), "waiting")
        self.assertEqual(claim_phone_points(PHONE, ACCOUNT, staff_ref="s").claimed, 0)
        self.assertEqual(self.door.calls, [])

    def test_confirming_the_payment_counts_them(self):
        order = self.sell()
        self.move(order.pk, "confirmed")
        self.move(order.pk, "confirmed")
        self.assertEqual(self.state(), "pending")

    def test_the_confirmed_account_gets_them_once_the_order_is_paid(self):
        order = self.sell(account=True)
        self.assertEqual(self.door.calls, [])
        self.move(order.pk, "confirmed")
        self.move(order.pk, "confirmed")
        self.assertEqual(self.door.calls, [(ACCOUNT, 5)])
        self.assertEqual(self.state(), "credited")

    def test_a_repeat_counts_the_points_on_the_total_of_the_order(self):
        key = str(uuid.uuid4())
        self.charge("1", "kg", customer_phone=PHONE, sale_key=key)
        sold = ChargeKey.objects.get()
        sold.quote = None
        sold.save()

        again = self.charge("1", "kg", customer_phone=PHONE, sale_key=key, wants_points=True)

        self.assertEqual(again.json()["points"]["outcome"], "awarded_to_phone")
        self.assertEqual(PhonePoints.objects.get().order_total, Decimal("200.00"))

    def test_a_cancelled_order_gives_no_points_when_its_ticket_comes_again(self):
        key = str(uuid.uuid4())
        self.charge("1", "kg", customer_phone=PHONE, sale_key=key)
        self.move(PanelOrder.objects.get().pk, "cancelled")

        again = self.charge("1", "kg", customer_phone=PHONE, sale_key=key, wants_points=True)

        self.assertEqual(again.json()["points"], {"outcome": "not_eligible", "points": 0})
        self.assertFalse(PhonePoints.objects.exists())

    def test_a_cancelled_sale_keeps_no_points(self):
        for channel in ("whatsapp", "mostrador"):
            with self.subTest(channel):
                PhonePoints.objects.all().delete()
                order = self.sell(channel)
                self.move(order.pk, "cancelled")
                self.assertEqual(self.state(), "void")
                self.assertEqual(claim_phone_points(PHONE, ACCOUNT, staff_ref="s").claimed, 0)

    def test_cancelling_takes_them_back_from_the_account_once(self):
        order = self.sell("mostrador", account=True)
        self.move(order.pk, "cancelled")
        self.move(order.pk, "cancelled")
        self.assertEqual(self.door.calls, [(ACCOUNT, 5), (ACCOUNT, -5)])
        self.assertEqual(self.state(), "void")

    def test_a_door_down_never_blocks_the_move_and_a_repeat_finishes(self):
        order = self.sell("mostrador", account=True)
        self.door.down = True
        with self.assertLogs("ventas.puntos_telefono", level="WARNING") as logs:
            self.move(order.pk, "cancelled")
        self.assertNotIn(PHONE, "\n".join(logs.output))
        self.assertEqual(PanelOrder.objects.get().status, "cancelled")

        self.door.down = False
        self.move(order.pk, "cancelled")
        self.assertEqual(self.door.calls[-1], (ACCOUNT, -5))

    def test_any_failure_of_the_points_leaves_the_move_done(self):
        order = self.sell()
        with (
            mock.patch("ventas.puntos_telefono._activate", side_effect=RuntimeError("boom")),
            self.assertLogs("ventas.puntos_telefono", level="WARNING"),
        ):
            answer = self.move(order.pk, "confirmed")
        self.assertEqual(answer.status_code, 302)
        self.assertEqual(PanelOrder.objects.get().status, "confirmed")

    def test_waiting_and_taken_back_points_do_not_raise_the_level(self):
        from ventas.puntos_telefono import _spend_before

        order = self.sell()
        self.assertEqual(_spend_before(PHONE, None), Decimal("0"))
        self.move(order.pk, "confirmed")
        self.assertEqual(_spend_before(PHONE, None), Decimal("100.00"))
        self.move(order.pk, "cancelled")
        self.assertEqual(_spend_before(PHONE, None), Decimal("0"))


class RefundUnderWayTests(RefundSetupMixin, WebhookCase):
    def setUp(self):
        super().setUp()
        self.provider.refund = mock.Mock(return_value={"id": "re_real_1", "status": "pending"})
        self.refund()
        self.client.cookies.pop("messages", None)

    def test_the_order_cannot_move_forward_and_the_reason_is_said(self):
        answer = self.client.post(
            reverse("orders:mover", args=[self.order.pk]), {"status": "preparing"}
        )
        self.assertContains(answer, "reembolso de este pedido sigue en proceso", status_code=409)
        self.assertEqual(PanelOrder.objects.get().status, "confirmed")

    def test_the_delivery_code_does_not_hand_it_over_either(self):
        with mock.patch("ventas.delivery.redeem") as redeem:
            self.client.post(
                reverse("orders:validar_codigo"), {"order": str(self.order.pk), "code": "1"}
            )
        redeem.assert_not_called()
