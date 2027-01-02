"""`/api/v1/trabajo/tablero/` and its moves: each person sees and moves only what is theirs."""

import json
import uuid
from datetime import timedelta
from unittest import mock

from django.db import models
from django.test import TestCase
from django.utils import timezone

from api.tests.test_cuenta import (
    browser,
    make_account,
    make_order,
    open_session,
    save_row,
    with_key,
)
from cuentas import equipo, turnos
from ventas import avance, delivery
from ventas.models import (
    DeliveryCode,
    OrderAssignment,
    OrderPayment,
    OrderRefund,
    OrderRoute,
    PanelOrder,
)
from ventas.services import GatewayError
from ventas.tests.support import FakeGateway, make_store
from ventas.ventana import DeliveryWindow

BOARD = "/api/v1/trabajo/tablero/"
BETO = uuid.UUID("00000000-0000-4000-8000-00000000b001")
LUIS = uuid.UUID("00000000-0000-4000-8000-00000000b002")
ANA = uuid.UUID("00000000-0000-4000-8000-00000000a001")


class BoardCase(TestCase):
    # A card order has a delivery code from the moment it is paid; a counter one has none.
    with_code = False
    # Each one takes their own orders; dealing them out is in `test_turnos`.
    automatic = False

    @classmethod
    def setUpTestData(cls):
        store = make_store()
        cls.ids = {key: store[key].pk for key in ("bistec", "molida", "camiseta")}

    def setUp(self):
        self.gateway = FakeGateway.from_cases(self.ids)
        patcher = mock.patch("ventas.services.get_gateway", return_value=self.gateway)
        patcher.start()
        self.addCleanup(patcher.stop)
        make_account(BETO, "Beto Salas")
        self.beto = equipo.agregar(BETO, "Beto")
        self.luis = equipo.agregar(LUIS, "Luis")
        turnos.poner_modo(self.automatic, "duena")

    def board(self, account=BETO):
        response = with_key(account).get(BOARD)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def move(self, order_id, to, account=BETO, **more):
        return with_key(account).post(
            f"/api/v1/trabajo/pedidos/{order_id}/mover/", {"a": to, **more}, format="json"
        )

    def ids_in(self, board, column):
        return [order["id"] for order in board["pedidos"][column]]

    def status(self, order_id):
        return PanelOrder.objects.get(pk=order_id).status

    def on_the_road(self, account=LUIS, **order):
        equipo.poner_reparto(self.luis.pk, True)
        order_id = make_order(status="ready", delivery="delivery", **order)
        self.code = delivery.issue(order_id, self.gateway) if self.with_code else None
        self.assertEqual(self.move(order_id, "out_for_delivery", account).status_code, 200)
        return order_id


class ButcherTests(BoardCase):
    def test_the_board_has_three_stages_and_the_orders_nobody_took(self):
        new = make_order(status="confirmed", kilos="2.000")
        make_order(status="ready", delivery="delivery")
        make_order(status="delivered")

        board = self.board()

        self.assertEqual(board["papel"], "carnicero")
        self.assertEqual(
            [column["titulo"] for column in board["columnas"]],
            ["Tomado", "En preparación", "Listo"],
        )
        self.assertEqual([order["id"] for order in board["nuevos"]], [str(new)])
        self.assertEqual(board["nuevos"][0]["articulos"], ["2 kg Arrachera"])
        self.assertEqual(board["nuevos"][0]["mueve"], {"a": "taken", "texto": "Tomar pedido"})
        self.assertEqual(
            {column: self.ids_in(board, column) for column in board["pedidos"]},
            {"taken": [], "preparing": [], "ready": []},
        )

    def test_it_says_whether_the_store_is_open(self):
        for is_open in (True, False):
            with self.subTest(is_open), mock.patch.object(DeliveryWindow, "is_open", is_open):
                self.assertIs(self.board()["abierta"], is_open)

    def test_an_order_goes_from_taken_to_ready_in_the_hands_of_one_person(self):
        order = make_order(status="confirmed")

        taken = self.move(order, "taken").json()

        self.assertEqual(self.ids_in(taken, "taken"), [str(order)])
        self.assertEqual(self.status(order), "confirmed")
        self.assertEqual(self.board(LUIS)["nuevos"], [])
        self.assertEqual(
            self.ids_in(self.move(order, "preparing").json(), "preparing"), [str(order)]
        )
        self.assertEqual(self.status(order), "preparing")
        ready = self.move(order, "ready").json()
        self.assertEqual(ready["pedidos"]["ready"][0]["estado"], "Listo para recoger")
        self.assertIsNone(ready["pedidos"]["ready"][0]["mueve"])
        row = OrderAssignment.objects.get(order_id=order)
        self.assertEqual((row.staff_ref, row.staff_name), (str(BETO), "Beto"))
        self.assertIsNotNone(row.finished_at)

    def test_the_button_of_ready_says_how_the_order_leaves(self):
        order = make_order(status="confirmed", delivery="delivery")
        self.move(order, "taken")

        board = self.move(order, "preparing").json()

        self.assertEqual(
            board["pedidos"]["preparing"][0]["mueve"], {"a": "ready", "texto": "Listo para envío"}
        )

    def test_the_note_is_only_what_the_customer_wrote(self):
        order = make_order(status="confirmed")
        for saved, shown in (
            ("[Tienda en línea]", ""),
            ("[Tienda en línea] Sin grasa, por favor.", "Sin grasa, por favor."),
            (None, ""),
        ):
            with self.subTest(saved=saved):
                models.QuerySet(PanelOrder).filter(pk=order).update(notes=saved)

                self.assertEqual(self.board()["nuevos"][0]["nota"], shown)

    def test_the_first_one_to_take_it_keeps_it(self):
        order = make_order(status="confirmed")
        self.move(order, "taken", LUIS)

        late = self.move(order, "taken")

        self.assertEqual((late.status_code, late.json()["detail"]), (409, "Ya lo tomó Luis."))
        self.assertEqual(OrderAssignment.objects.get(order_id=order).staff_ref, str(LUIS))

    def test_a_new_order_can_be_dropped_straight_on_preparing(self):
        order = make_order(status="confirmed")

        self.assertEqual(self.move(order, "preparing").status_code, 200)
        self.assertEqual(self.status(order), "preparing")
        self.assertEqual(OrderAssignment.objects.get(order_id=order).staff_ref, str(BETO))

    def test_nobody_moves_or_sees_what_another_person_has(self):
        order = make_order(status="confirmed")
        self.move(order, "taken", LUIS)
        self.move(order, "preparing", LUIS)

        self.assertEqual(self.move(order, "ready").status_code, 409)
        self.assertNotIn(str(order), json.dumps(self.board()))
        self.assertEqual(self.status(order), "preparing")

    def test_a_stage_that_is_not_theirs_is_refused(self):
        order = make_order(status="confirmed", delivery="delivery")
        self.move(order, "taken")
        for stage in ("ready", "delivered", "cancelled", "nada"):
            self.assertEqual(self.move(order, stage).status_code, 422, stage)
        self.assertEqual(self.status(order), "confirmed")
        # Ready, but not the turn of this person to deliver.
        self.move(order, "preparing")
        self.move(order, "ready")
        self.assertEqual(self.move(order, "out_for_delivery").status_code, 422)

    def test_an_order_that_waits_for_its_refund_stays(self):
        order = make_order(status="confirmed")
        save_row(
            OrderRefund(
                id=1,
                order_id=order,
                payment_id=1,
                amount_minor=1000,
                currency="MXN",
                reason="Se canceló",
                requested_by="duena",
            )
        )

        self.assertEqual(self.move(order, "taken").status_code, 409)
        self.assertFalse(OrderAssignment.objects.exists())

    def test_what_the_store_refuses_is_said_and_not_kept(self):
        order = make_order(status="confirmed")
        self.move(order, "taken")
        self.gateway.errors["set_order_status"] = GatewayError("invalid_transition")

        self.assertEqual(self.move(order, "preparing").status_code, 409)


class CourierTests(BoardCase):
    def test_the_switch_changes_the_whole_board(self):
        ready = make_order(status="ready", delivery="delivery")
        make_order(status="ready", delivery="pickup")
        make_order(status="confirmed")
        equipo.poner_reparto(self.luis.pk, True)

        board = self.board(LUIS)

        self.assertEqual(board["papel"], "repartidor")
        self.assertEqual(
            [column["titulo"] for column in board["columnas"]],
            ["Listo para ruta", "En ruta", "Entregado"],
        )
        self.assertEqual(self.ids_in(board, "ready"), [str(ready)])
        self.assertEqual(board["nuevos"], [])
        equipo.poner_reparto(self.luis.pk, False)
        self.assertEqual(self.board(LUIS)["papel"], "carnicero")

    def test_the_door_and_the_phone_show_only_on_the_road_and_only_to_who_goes(self):
        equipo.poner_reparto(self.luis.pk, True)
        equipo.poner_reparto(self.beto.pk, True)
        order = make_order(
            status="ready", delivery="delivery", phone="+52 444 123 45 67", total="987.65"
        )
        models.Model.save(
            self._with_address(order, "Calle Falsa 123, Centro"), update_fields=["delivery_address"]
        )
        self.assertNotIn("Calle Falsa", json.dumps(self.board(LUIS)))

        board = self.move(order, "out_for_delivery", LUIS).json()

        card = board["pedidos"]["out_for_delivery"][0]
        self.assertEqual(card["direccion"], "Calle Falsa 123, Centro")
        self.assertEqual(card["telefono"], "+52 444 123 45 67")
        self.assertNotIn(str(order), json.dumps(self.board()))
        self.assertEqual(self.move(order, "delivered").status_code, 404)
        done = self.move(order, "delivered", LUIS).json()["pedidos"]["delivered"][0]
        self.assertEqual((done["direccion"], done["telefono"]), ("", "********67"))
        # Whoever carries it never reads what it cost.
        self.assertNotIn("987", json.dumps([board, self.board(LUIS)]))

    def _with_address(self, order_id, text):
        order = PanelOrder.objects.get(pk=order_id)
        order.delivery_address = {"text": text}
        return order

    def test_the_note_does_not_give_the_phone_before_the_road(self):
        equipo.poner_reparto(self.luis.pk, True)
        note = "[Tienda en línea] Sin grasa. Llama al 444 123-4567, casa azul"
        new = make_order(status="confirmed")
        ready = make_order(status="ready", delivery="delivery")
        for order in PanelOrder.objects.filter(pk__in=[new, ready]):
            order.notes = note
            models.Model.save(order, update_fields=["notes"])

        self.assertEqual(
            self.board()["nuevos"][0]["nota"], "Sin grasa. Llama al (teléfono), casa azul"
        )
        self.assertEqual(self.board(LUIS)["pedidos"]["ready"][0]["nota"], "")
        board = self.move(ready, "out_for_delivery", LUIS).json()
        self.assertEqual(
            board["pedidos"]["out_for_delivery"][0]["nota"],
            "Sin grasa. Llama al 444 123-4567, casa azul",
        )

    def test_a_repeated_departure_keeps_the_trip(self):
        equipo.poner_reparto(self.luis.pk, True)
        order = make_order(status="ready", delivery="delivery")
        leave = self.gateway.set_order_status

        def the_other_press_won(order_id, status, actor=None):
            leave(order_id, status, actor)
            raise GatewayError("invalid_transition")

        with mock.patch.object(self.gateway, "set_order_status", the_other_press_won):
            refused = self.move(order, "out_for_delivery", LUIS)

        self.assertEqual(refused.status_code, 409)
        self.assertIsNone(OrderRoute.objects.get(order_id=order).released_at)
        self.assertEqual(self.ids_in(self.board(LUIS), "out_for_delivery"), [str(order)])

    def test_an_order_paid_online_is_never_delivered_without_its_code(self):
        order = self.on_the_road()
        save_row(OrderPayment(order_id=order, amount_minor=25000, currency="mxn", status="paid"))

        refused = self.move(order, "delivered", LUIS)

        self.assertEqual(
            (refused.status_code, refused.json()["detail"]),
            (422, "Ese pedido no tiene código. Avisa a la tienda."),
        )
        self.assertEqual(self.status(order), "out_for_delivery")

    def test_the_first_one_to_leave_takes_it(self):
        equipo.poner_reparto(self.beto.pk, True)
        # Luis pressed a moment before; the board of Beto still shows it.
        again = make_order(status="ready", delivery="delivery")
        OrderRoute.objects.create(order_id=again, staff_ref=str(LUIS), staff_name="Luis")

        response = self.move(again, "out_for_delivery")

        self.assertEqual(
            (response.status_code, response.json()["detail"]), (409, "Ya salió con él Luis.")
        )
        self.assertEqual(self.status(again), "ready")

    def test_an_order_the_panel_sent_out_waits_for_one_of_the_two_who_deliver(self):
        equipo.poner_reparto(self.beto.pk, True)
        equipo.poner_reparto(self.luis.pk, True)
        order = make_order(status="ready", delivery="delivery", phone="+52 444 123 45 67")

        avance.advance(order, "out_for_delivery", staff="duena")

        for account in (BETO, LUIS):
            board = self.board(account)
            self.assertEqual(self.ids_in(board, "ready"), [str(order)])
            card = board["pedidos"]["ready"][0]
            self.assertEqual(card["mueve"]["a"], "out_for_delivery")
            # Nobody carries it yet, so nobody reads the phone.
            self.assertEqual(card["telefono"], "********67")
        taken = self.move(order, "out_for_delivery", LUIS)
        self.assertEqual(taken.status_code, 200, taken.content)
        self.assertEqual(self.ids_in(taken.json(), "out_for_delivery"), [str(order)])
        self.assertEqual(self.ids_in(self.board(), "ready"), [])
        self.assertEqual(self.move(order, "out_for_delivery").status_code, 404)
        self.assertEqual(self.move(order, "delivered", LUIS).status_code, 200)
        self.assertEqual(self.status(order), "delivered")

    def test_a_move_the_store_refuses_lets_the_order_go(self):
        equipo.poner_reparto(self.luis.pk, True)
        order = make_order(status="ready", delivery="delivery")
        self.gateway.errors["set_order_status"] = GatewayError("invalid_transition")

        self.assertEqual(self.move(order, "out_for_delivery", LUIS).status_code, 409)
        self.assertIsNotNone(OrderRoute.objects.get(order_id=order).released_at)

    def test_an_order_with_a_code_is_delivered_only_with_it(self):
        self.with_code = True
        order = self.on_the_road()
        code = self.code
        wrong = "000000" if code != "000000" else "111111"
        self.assertTrue(self.board(LUIS)["pedidos"]["out_for_delivery"][0]["pide_codigo"])

        self.assertEqual(self.move(order, "delivered", LUIS).status_code, 422)
        self.assertEqual(
            self.move(order, "delivered", LUIS, codigo=wrong).json()["detail"],
            "Código incorrecto. Quedan 4 intentos.",
        )
        self.assertEqual(self.status(order), "out_for_delivery")
        self.assertEqual(self.move(order, "delivered", LUIS, codigo=code).status_code, 200)

        self.assertEqual(self.status(order), "delivered")
        self.assertEqual(DeliveryCode.objects.get(pk=order).used_by, str(LUIS))
        self.assertIsNotNone(OrderRoute.objects.get(order_id=order).delivered_at)

    def test_five_wrong_codes_lock_it(self):
        self.with_code = True
        order = self.on_the_road()
        code = self.code
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(5):
            self.move(order, "delivered", LUIS, codigo=wrong)

        self.assertIn("bloqueó", self.move(order, "delivered", LUIS, codigo=code).json()["detail"])
        self.assertEqual(self.status(order), "out_for_delivery")

    def test_the_delivered_column_is_of_today(self):
        old, new = self.on_the_road(), self.on_the_road()
        for order in (old, new):
            self.move(order, "delivered", LUIS)
        OrderRoute.objects.filter(order_id=old).update(
            delivered_at=timezone.now() - timedelta(days=1, hours=1)
        )

        self.assertEqual(self.ids_in(self.board(LUIS), "delivered"), [str(new)])


class SwitchTests(BoardCase):
    def test_what_was_not_started_goes_back_and_what_was_stays_theirs(self):
        taken, started = make_order(status="confirmed"), make_order(status="confirmed")
        self.move(taken, "taken", LUIS)
        self.move(started, "preparing", LUIS)

        worker, half_done = equipo.poner_reparto(self.luis.pk, True)

        self.assertEqual((worker.role, half_done), ("repartidor", 1))
        self.assertEqual([o["id"] for o in self.board()["nuevos"]], [str(taken)])
        self.assertEqual([o["id"] for o in self.board(LUIS)["pendientes"]], [str(started)])
        self.assertEqual(self.move(started, "ready", LUIS).status_code, 200)
        self.assertEqual(self.move(taken, "taken").status_code, 200)
        self.assertEqual(OrderAssignment.objects.get(order_id=taken).staff_name, "Beto")

    def test_what_is_on_the_road_is_finished_by_who_left_with_it(self):
        order = self.on_the_road()
        equipo.poner_reparto(self.luis.pk, False)

        self.assertEqual([o["id"] for o in self.board(LUIS)["pendientes"]], [str(order)])
        self.assertEqual(self.move(order, "delivered", LUIS).status_code, 200)

    def test_whoever_leaves_the_team_lets_go_of_what_they_did_not_start(self):
        order = make_order(status="confirmed")
        self.move(order, "taken", LUIS)
        equipo.poner_reparto(self.luis.pk, True)
        self.move(order, "taken")

        equipo.quitar(self.beto.pk)

        self.assertIsNotNone(OrderAssignment.objects.get(order_id=order).released_at)
        self.assertEqual(with_key(BETO).get(BOARD).status_code, 403)

    def test_what_was_on_the_road_of_who_leaves_the_team_waits_for_another(self):
        order = self.on_the_road()
        equipo.poner_reparto(self.beto.pk, True)

        equipo.quitar(self.luis.pk)

        self.assertIsNotNone(OrderRoute.objects.get(order_id=order).released_at)
        self.assertEqual(self.ids_in(self.board(), "ready"), [str(order)])
        self.assertEqual(self.move(order, "out_for_delivery").status_code, 200)
        self.assertEqual(self.move(order, "delivered").status_code, 200)
        self.assertEqual(OrderRoute.objects.get(order_id=order).staff_name, "Beto")


class DoorTests(BoardCase):
    def test_only_the_team_gets_in(self):
        make_account(ANA, "Ana Ruiz")
        order = make_order(status="confirmed")

        self.assertEqual(with_key(ANA).get(BOARD).status_code, 403)
        self.assertEqual(self.move(order, "taken", ANA).status_code, 403)
        answer = self.client.get(BOARD)
        self.assertEqual(answer.status_code, 401)
        # Shown as it is, on the board and in every section of the account.
        self.assertEqual(answer.json()["detail"], "Entra a tu cuenta para ver esto.")

    def test_the_browser_needs_its_csrf_token(self):
        order = make_order(status="confirmed")
        client = browser()
        open_session(client, BETO)
        url = f"/api/v1/trabajo/pedidos/{order}/mover/"
        # Signing in changes the token.
        token = client.cookies["csrftoken"].value

        self.assertEqual(client.post(url, {"a": "taken"}, format="json").status_code, 403)
        self.assertEqual(
            client.post(url, {"a": "taken"}, format="json", HTTP_X_CSRFTOKEN=token).status_code, 200
        )

    def test_a_body_that_makes_no_sense_is_400(self):
        order = make_order(status="confirmed")

        for body in ({}, {"a": 3}, {"a": "taken", "codigo": 5}, []):
            response = with_key(BETO).post(
                f"/api/v1/trabajo/pedidos/{order}/mover/", body, format="json"
            )
            self.assertEqual(response.status_code, 400, body)
