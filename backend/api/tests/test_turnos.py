"""Whose turn it is (`cuentas.turnos`): each order reaches one person, and nobody shares one."""

import threading
import uuid
from datetime import timedelta
from functools import partial
from unittest import mock

from django.db import connection
from django.test import TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone

from api.tests.test_cuenta import make_order, save_row
from api.tests.test_tablero import BETO, LUIS, BoardCase
from cuentas import equipo, turnos
from cuentas.models import Trabajador
from ventas.models import OrderAssignment, OrderRefund, PanelOrder, release_order, take_order

MARTA = uuid.UUID("00000000-0000-4000-8000-00000000b003")


def paid(how_many=1):
    """The ids of that many paid orders, the oldest first."""
    return [str(make_order(status="confirmed")) for _ in range(how_many)]


def refund(order):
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


class TurnCase(BoardCase):
    automatic = True

    def setUp(self):
        super().setUp()
        self.marta = equipo.agregar(MARTA, "Marta")

    def in_hand(self, account):
        """What this person has to prepare, as their own board shows it."""
        board = self.board(account)
        return self.ids_in(board, "taken") + self.ids_in(board, "preparing")

    def finish(self, order, account):
        self.move(order, "preparing", account)
        return self.move(order, "ready", account).json()

    def leave(self, worker):
        """The board of this person stopped asking twenty minutes ago."""
        gone = timezone.now() - timedelta(minutes=20)
        Trabajador.objects.filter(pk=worker.pk).update(seen_at=gone)


class DealtOutTests(TurnCase):
    def test_the_fourth_order_is_for_the_first_of_the_three_who_finishes(self):
        orders = paid(4)

        self.assertEqual(self.in_hand(BETO), [orders[0]])
        self.assertEqual(self.in_hand(LUIS), [orders[1]])
        self.assertEqual(self.in_hand(MARTA), [orders[2]])
        waiting = self.board(BETO)
        self.assertEqual((waiting["modo"], waiting["en_fila"]), ("automatico", 1))
        self.assertEqual(waiting["nuevos"], [])

        after = self.finish(orders[1], LUIS)

        self.assertEqual(self.ids_in(after, "taken"), [orders[3]])
        self.assertEqual(after["en_fila"], 0)
        self.assertEqual(self.in_hand(BETO), [orders[0]])
        self.assertEqual(self.in_hand(MARTA), [orders[2]])

    def test_the_turn_is_of_who_has_waited_the_longest(self):
        for account in (MARTA, BETO, LUIS):
            self.board(account)
        order = paid()

        self.assertEqual(self.in_hand(LUIS), [])
        self.assertEqual(self.in_hand(MARTA), order)

    def test_whoever_finishes_goes_to_the_end_of_the_line(self):
        first = paid()
        self.assertEqual(self.in_hand(BETO), first)
        self.board(LUIS)
        self.finish(first[0], BETO)
        second = paid()

        self.assertEqual(self.in_hand(BETO), [])
        self.assertEqual(self.in_hand(LUIS), second)

    def test_who_delivers_and_who_is_not_here_get_none(self):
        equipo.poner_reparto(self.luis.pk, True)
        self.board(LUIS)
        self.board(MARTA)
        self.leave(self.marta)
        paid(3)

        self.board(BETO)

        self.assertEqual(
            list(OrderAssignment.objects.values_list("staff_ref", flat=True)), [str(BETO)]
        )

    def test_what_they_did_not_start_goes_to_another_when_they_leave(self):
        order = paid()
        self.assertEqual(self.in_hand(BETO), order)
        self.leave(self.beto)

        self.assertEqual(self.in_hand(LUIS), order)
        self.assertEqual(self.in_hand(BETO), [])

    def test_what_they_started_or_the_owner_gave_them_stays_theirs(self):
        started = paid()[0]
        self.board(BETO)
        self.move(started, "preparing")
        self.leave(self.beto)
        given = paid()[0]
        equipo.asignar(PanelOrder.objects.get(pk=given), self.marta)

        self.assertEqual(self.in_hand(LUIS), [])
        self.assertEqual(self.in_hand(BETO), [started])
        self.assertEqual(self.in_hand(MARTA), [given])

    def test_the_one_the_owner_chose_keeps_it_even_if_it_was_already_theirs(self):
        order = paid()[0]
        self.assertEqual(self.in_hand(BETO), [order])

        equipo.asignar(PanelOrder.objects.get(pk=order), self.beto)
        self.leave(self.beto)

        self.assertEqual(self.in_hand(LUIS), [])
        self.assertEqual(self.in_hand(BETO), [order])

    def test_an_order_that_cannot_be_prepared_waits_aside(self):
        second_lot, being_refunded, good = paid(3)
        refund(being_refunded)
        monitor = mock.Mock(waiting_ids={uuid.UUID(second_lot)})

        with mock.patch("ventas.segundo_lote.monitor", return_value=monitor):
            self.assertEqual(self.in_hand(BETO), [good])
            self.assertEqual(self.board(BETO)["en_fila"], 0)

    def test_an_order_refunded_in_their_hands_does_not_hold_their_turn(self):
        order = paid()[0]
        self.assertEqual(self.in_hand(BETO), [order])
        refund(order)
        following = paid()[0]

        self.assertIn(following, self.in_hand(BETO))

    def test_nobody_jumps_the_line(self):
        first, second = paid(2)
        self.board(BETO)

        refused = self.move(second, "taken")

        self.assertEqual(refused.status_code, 409)
        self.assertEqual(self.ids_in(refused.json()["tablero"], "taken"), [first])
        self.assertFalse(OrderAssignment.objects.filter(order_id=second).exists())


class EachOneTakesTests(TurnCase):
    automatic = False

    def new(self, board):
        return [order["id"] for order in board["nuevos"]]

    def test_the_second_one_to_press_gets_what_is_left_and_takes_that(self):
        first, second, third = paid(3)
        for account in (BETO, LUIS):
            self.assertEqual(self.new(self.board(account)), [first, second, third])
        self.assertEqual(self.move(first, "taken", LUIS).status_code, 200)

        late = self.move(first, "taken", BETO)

        self.assertEqual((late.status_code, late.json()["detail"]), (409, "Ya lo tomó Luis."))
        self.assertEqual(self.new(late.json()["tablero"]), [second, third])
        self.assertEqual(self.ids_in(self.move(second, "taken", BETO).json(), "taken"), [second])
        self.assertEqual(self.new(self.board(MARTA)), [third])

    def test_nothing_is_dealt(self):
        order = paid()

        board = self.board()

        self.assertEqual((board["modo"], board["en_fila"]), ("libre", 0))
        self.assertEqual(self.new(board), order)
        self.assertFalse(OrderAssignment.objects.exists())


@skipUnlessDBFeature("has_select_for_update")
class SameMomentTests(TransactionTestCase):
    """At the very same moment, against Postgres: SQLite has one writer and cannot show it."""

    def at_once(self, *jobs):
        start, errors = threading.Barrier(len(jobs)), []

        def run(job):
            try:
                start.wait(10)
                job()
            except Exception as error:
                errors.append(error)
            finally:
                connection.close()

        threads = [threading.Thread(target=run, args=(job,)) for job in jobs]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        self.assertEqual(errors, [])

    def press(self, order):
        kept = []

        def take(who):
            kept.append(take_order(order, f"person-{who}").staff_ref)

        self.at_once(*(partial(take, who) for who in range(8)))
        self.assertEqual(len(kept), 8)
        self.assertEqual(set(kept), {OrderAssignment.objects.get(order_id=order).staff_ref})

    def test_eight_people_press_and_one_keeps_it(self):
        self.press(uuid.uuid4())

    def test_eight_people_go_for_one_that_was_let_go(self):
        order = uuid.uuid4()
        take_order(order, "someone")
        release_order(order)

        self.press(order)

        self.assertNotEqual(OrderAssignment.objects.get(order_id=order).staff_ref, "someone")

    def test_six_boards_ask_and_each_person_gets_one(self):
        now = timezone.now()
        for number, name in enumerate(("Beto", "Luis", "Marta")):
            Trabajador.objects.create(
                account_id=uuid.uuid4(), name=name, connected_at=now, seen_at=now
            )
            self.assertEqual(Trabajador.objects.count(), number + 1)
        orders = paid(4)

        self.at_once(*[turnos.repartir] * 6)

        dealt = list(OrderAssignment.objects.order_by("order_id"))
        self.assertEqual(len({row.staff_ref for row in dealt}), 3)
        self.assertEqual({str(row.order_id) for row in dealt}, set(orders[:3]))
        self.assertEqual(len(dealt), 3)
