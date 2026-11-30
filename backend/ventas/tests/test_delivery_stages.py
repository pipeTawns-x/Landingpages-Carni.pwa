"""The stages of an order after it is prepared depend on how it leaves the store (E9).

Pick-up: Listo para recoger -> Entregado. Delivery: Listo para envío -> En camino -> Entregado.
The map is the one of `set_order_status` (migration 20261129000002). The move view enforces it on
the server too, so a pick-up order can never be "En camino" even with a forged POST.
"""

from django.test import SimpleTestCase
from django.urls import reverse

from ventas import domain
from ventas.models import PanelOrder
from ventas.tests.support import SalesTestCase
from ventas.tests.test_dashboard import make_order, messages_of


class StageMapTests(SimpleTestCase):
    def test_what_each_stage_allows_depends_on_how_the_order_leaves(self):
        cases = (
            ("pending", "pickup", ("confirmed", "cancelled")),
            ("confirmed", "delivery", ("preparing", "cancelled")),
            ("preparing", "pickup", ("ready", "cancelled")),
            ("preparing", "delivery", ("ready", "cancelled")),
            ("ready", "pickup", ("delivered", "cancelled")),
            ("ready", "delivery", ("out_for_delivery", "cancelled")),
            ("out_for_delivery", "delivery", ("delivered", "cancelled")),
            ("delivered", "pickup", ()),
            ("delivered", "delivery", ()),
            ("cancelled", "delivery", ()),
        )
        for status, delivery_type, expected in cases:
            with self.subTest(status=status, delivery_type=delivery_type):
                self.assertEqual(domain.allowed_moves(status, delivery_type), expected)

    def test_a_pickup_order_never_reaches_out_for_delivery(self):
        for status in domain.STATUSES:
            with self.subTest(status=status):
                self.assertNotIn("out_for_delivery", domain.allowed_moves(status, "pickup"))

    def test_the_ready_stage_is_worded_by_how_the_order_leaves(self):
        self.assertEqual(domain.status_label("ready", "pickup"), "Listo para recoger")
        self.assertEqual(domain.status_label("ready", "delivery"), "Listo para envío")
        self.assertEqual(domain.status_label("out_for_delivery", "delivery"), "En camino")
        self.assertEqual(domain.status_label("preparing", "pickup"), "En preparación")
        self.assertEqual(domain.status_label("delivered", "delivery"), "Entregado")

    def test_the_buttons_say_where_the_order_goes(self):
        self.assertEqual(domain.move_label("ready", "pickup"), "Listo para recoger")
        self.assertEqual(domain.move_label("ready", "delivery"), "Listo para envío")
        self.assertEqual(domain.move_label("out_for_delivery", "delivery"), "En camino")
        self.assertEqual(domain.move_label("delivered", "pickup"), "Entregado")


class MoveCase(SalesTestCase):
    def move(self, order, status, **extra):
        return self.client.post(
            reverse("orders:mover", args=[order.pk]), {"status": status, **extra}
        )

    def status_of(self, order):
        return PanelOrder.objects.get(pk=order.pk).status


class EachTransitionTests(MoveCase):
    def assert_moves(self, delivery_type, start, target):
        order = make_order(start, "Ana", delivery_type=delivery_type)

        response = self.move(order, target)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.status_of(order), target)
        self.assertEqual(self.gateway.moves, [(order.pk, target, str(self.admin_id))])

    def test_pickup_confirmed_to_preparing(self):
        self.assert_moves("pickup", "confirmed", "preparing")

    def test_pickup_preparing_to_ready(self):
        self.assert_moves("pickup", "preparing", "ready")

    def test_pickup_ready_to_delivered(self):
        self.assert_moves("pickup", "ready", "delivered")

    def test_delivery_preparing_to_ready(self):
        self.assert_moves("delivery", "preparing", "ready")

    def test_delivery_ready_to_out_for_delivery(self):
        self.assert_moves("delivery", "ready", "out_for_delivery")

    def test_delivery_out_for_delivery_to_delivered(self):
        self.assert_moves("delivery", "out_for_delivery", "delivered")


class RefusedMovesTests(MoveCase):
    def assert_refused(self, order, status, expected_status, code=409):
        before = self.status_of(order)

        response = self.move(order, status)

        self.assertEqual(response.status_code, code)
        self.assertEqual(self.status_of(order), before)
        self.assertEqual(self.gateway.moves, [])
        self.assertEqual(before, expected_status)
        return response

    def test_a_pickup_order_cannot_go_out_for_delivery(self):
        order = make_order("ready", "Ana", delivery_type="pickup")

        self.assert_refused(order, "out_for_delivery", "ready", code=422)

    def test_a_delivery_order_cannot_skip_en_camino(self):
        order = make_order("ready", "Ana", delivery_type="delivery")

        self.assert_refused(order, "delivered", "ready", code=422)

    def test_a_move_no_type_allows_from_that_stage_answers_409_and_says_why(self):
        order = make_order("pending", "Ana")

        response = self.assert_refused(order, "delivered", "pending")

        self.assertEqual(
            messages_of(response), [("error", domain.ERROR_MESSAGES["invalid_transition"])]
        )

    def test_a_clerk_with_a_stale_board_gets_409_when_the_store_says_the_order_moved(self):
        # The view saw "ready" (pickup -> delivered looks fine); another clerk got there first and
        # the store, which locks the row, refuses. Nothing changes and the second clerk is told.
        order = make_order("ready", "Ana", delivery_type="pickup")
        from ventas.services import GatewayError

        self.gateway.errors["set_order_status"] = GatewayError("invalid_transition")

        response = self.move(order, "delivered")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.status_of(order), "ready")

    def test_a_status_that_does_not_exist_is_still_a_bad_request(self):
        order = make_order("ready", "Ana")

        self.assertEqual(self.move(order, "lost").status_code, 400)


class RepeatedMoveTests(MoveCase):
    def test_the_same_move_twice_has_no_second_effect(self):
        order = make_order("ready", "Ana", delivery_type="delivery")

        first = self.move(order, "out_for_delivery")
        second = self.move(order, "out_for_delivery")

        self.assertEqual((first.status_code, second.status_code), (302, 302))
        self.assertEqual(len(self.gateway.moves), 1)
        self.assertEqual(self.status_of(order), "out_for_delivery")
        # The first answer left its message in the session; the second adds the quiet one.
        self.assertEqual(messages_of(second)[-1], ("info", "El pedido ya estaba en ese estado."))

    def test_delivering_twice_awards_the_loyalty_points_once(self):
        from unittest import mock

        order = make_order("out_for_delivery", "Ana", delivery_type="delivery")

        with mock.patch("ventas.loyalty.award") as award:
            self.move(order, "delivered")
            self.move(order, "delivered")

        self.assertEqual(award.call_count, 1)


class BoardByDeliveryTypeTests(MoveCase):
    def board(self):
        return self.client.get(reverse("orders:board")).context

    def cards(self):
        return {o.customer_name: o for c in self.board()["columns"] for o in c["orders"]}

    def test_the_board_has_a_column_for_en_camino_between_ready_and_delivered(self):
        statuses = [column["status"] for column in self.board()["columns"]]

        self.assertEqual(
            statuses, ["confirmed", "preparing", "ready", "out_for_delivery", "delivered"]
        )

    def test_each_card_says_how_it_leaves_and_its_own_stage_and_buttons(self):
        make_order("ready", "Recoge", delivery_type="pickup")
        make_order("ready", "Envio", delivery_type="delivery")
        make_order("out_for_delivery", "Camino", delivery_type="delivery")

        cards = self.cards()

        self.assertEqual(
            (
                cards["Recoge"].status_label,
                cards["Recoge"].delivery_label,
                cards["Recoge"].is_delivery,
            ),
            ("Listo para recoger", "Recoger en tienda", False),
        )
        self.assertEqual(
            (
                cards["Envio"].status_label,
                cards["Envio"].delivery_label,
                cards["Envio"].is_delivery,
            ),
            ("Listo para envío", "Envío a domicilio", True),
        )
        self.assertEqual(cards["Camino"].status_label, "En camino")
        self.assertEqual(cards["Recoge"].moves, [("delivered", "Entregado")])
        self.assertEqual(cards["Envio"].moves, [("out_for_delivery", "En camino")])
        self.assertEqual(cards["Camino"].moves, [("delivered", "Entregado")])

    def test_an_order_in_transit_is_open_for_the_summary_and_late_alert(self):
        make_order("out_for_delivery", "Camino", delivery_type="delivery")

        context = self.board()

        self.assertEqual(context["open_count"], 1)
        self.assertEqual(context["today_count"], 1)
