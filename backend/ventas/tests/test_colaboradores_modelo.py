"""Who dispatches an order, and the ranking of the team.

The assignment lives in the `django` schema (a managed table); the order itself stays in the
Supabase view. Money never appears here; quantities are `Decimal`.
"""

import uuid
from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from ventas.models import (
    CollaboratorRank,
    OrderAssignment,
    assignees_for,
    claim_order,
    collaborator_ranking,
    finish_order,
    initials_of,
    release_order,
)

T0 = timezone.now().replace(microsecond=0)


def take(staff, name, *, lines=1, kilos="1.000", at=T0, minutes=None):
    """Claim a new order for `staff`; with `minutes`, finish it that many minutes later."""
    order_id = uuid.uuid4()
    claim_order(order_id, staff, staff_name=name, lines_count=lines, kilos=Decimal(kilos), now=at)
    if minutes is not None:
        finish_order(order_id, now=at + timedelta(minutes=minutes))
    return order_id


class ClaimTests(TestCase):
    def test_the_click_records_who_took_the_order_and_when(self):
        order_id = uuid.uuid4()
        row = claim_order(order_id, "staff-1", staff_name="Ana Ruiz", lines_count=3, now=T0)
        self.assertEqual(row.order_id, order_id)
        self.assertEqual(row.staff_ref, "staff-1")
        self.assertEqual(row.staff_name, "Ana Ruiz")
        self.assertEqual(row.started_at, T0)
        self.assertIsNone(row.finished_at)
        self.assertEqual(OrderAssignment.objects.count(), 1)

    def test_a_second_claim_keeps_the_first_collaborator(self):
        order_id = uuid.uuid4()
        claim_order(order_id, "staff-1", staff_name="Ana", now=T0)
        again = claim_order(order_id, "staff-2", staff_name="Beto", now=T0 + timedelta(minutes=1))
        self.assertEqual(again.staff_ref, "staff-1")
        self.assertEqual(again.started_at, T0)
        self.assertEqual(OrderAssignment.objects.count(), 1)

    def test_quantities_are_decimal_never_float(self):
        row = claim_order(uuid.uuid4(), "staff-1", lines_count=2, kilos=Decimal("1.250"), now=T0)
        row.refresh_from_db()
        self.assertIsInstance(row.kilos, Decimal)
        self.assertEqual(row.kilos, Decimal("1.250"))

    def test_an_order_has_one_assignment_in_the_database_too(self):
        order_id = uuid.uuid4()
        OrderAssignment.objects.create(order_id=order_id, staff_ref="a", started_at=T0)
        with self.assertRaises(IntegrityError), transaction.atomic():
            OrderAssignment.objects.create(order_id=order_id, staff_ref="b", started_at=T0)

    def test_the_table_refuses_what_makes_no_sense(self):
        cases = {
            "empty staff": {"staff_ref": ""},
            "negative lines": {"lines_count": -1},
            "negative kilos": {"kilos": Decimal("-0.001")},
            "end before start": {"finished_at": T0 - timedelta(seconds=1)},
            "finished and released": {"finished_at": T0, "released_at": T0},
        }
        for label, fields in cases.items():
            with self.subTest(label), self.assertRaises(IntegrityError), transaction.atomic():
                values = {"order_id": uuid.uuid4(), "staff_ref": "s", "started_at": T0, **fields}
                OrderAssignment.objects.create(**values)


class FinishTests(TestCase):
    def test_finishing_records_the_end(self):
        order_id = take("staff-1", "Ana", at=T0)
        row = finish_order(order_id, now=T0 + timedelta(minutes=12))
        self.assertEqual(row.finished_at, T0 + timedelta(minutes=12))
        self.assertEqual(row.duration, timedelta(minutes=12))

    def test_finishing_twice_keeps_the_first_end(self):
        order_id = take("staff-1", "Ana", at=T0)
        finish_order(order_id, now=T0 + timedelta(minutes=5))
        row = finish_order(order_id, now=T0 + timedelta(minutes=50))
        self.assertEqual(row.finished_at, T0 + timedelta(minutes=5))

    def test_an_order_nobody_took_has_nothing_to_finish(self):
        self.assertIsNone(finish_order(uuid.uuid4(), now=T0))

    def test_a_released_order_is_not_finished_and_does_not_count(self):
        order_id = take("staff-1", "Ana", at=T0)
        release_order(order_id, now=T0 + timedelta(minutes=2))
        self.assertIsNone(finish_order(order_id, now=T0 + timedelta(minutes=9)))
        self.assertEqual(collaborator_ranking(T0 - timedelta(days=1)), [])


class AssigneesTests(TestCase):
    def test_the_board_asks_once_for_all_its_orders(self):
        mine = take("staff-1", "Ana")
        nobody = uuid.uuid4()
        found = assignees_for([mine, nobody])
        self.assertEqual(set(found), {mine})
        self.assertEqual(found[mine].staff_name, "Ana")

    def test_no_orders_no_query_and_an_empty_dict(self):
        with self.assertNumQueries(0):
            self.assertEqual(assignees_for([]), {})


class RankingTests(TestCase):
    since = T0 - timedelta(days=1)

    def test_more_orders_rank_higher_then_more_lines_then_faster(self):
        for _ in range(3):
            take("ana", "Ana Ruiz", lines=2, minutes=10)
        for _ in range(2):
            take("beto", "Beto Paz", lines=5, minutes=20)
        take("caro", "Caro Gil", lines=9, minutes=5)
        take("dani", "Dani Lara", lines=9, minutes=30)
        ranking = collaborator_ranking(self.since)
        self.assertEqual([r.staff_ref for r in ranking], ["ana", "beto", "caro", "dani"])
        self.assertEqual([r.rank for r in ranking], [1, 2, 3, 4])

    def test_the_numbers_of_a_collaborator(self):
        take("ana", "Ana Ruiz", lines=4, kilos="2.500", minutes=10)
        take("ana", "Ana Ruiz", lines=6, kilos="1.500", minutes=20)
        (row,) = collaborator_ranking(self.since)
        self.assertIsInstance(row, CollaboratorRank)
        self.assertEqual(row.orders, 2)
        self.assertEqual(row.lines, 10)
        self.assertEqual(row.kilos, Decimal("4.000"))
        self.assertIsInstance(row.kilos, Decimal)
        self.assertEqual(row.avg_seconds, 15 * 60)
        self.assertEqual(row.name, "Ana Ruiz")
        self.assertEqual(row.initials, "AR")
        self.assertEqual(row.share, Decimal("1"))

    def test_the_bar_of_each_collaborator_is_relative_to_the_leader(self):
        for _ in range(4):
            take("ana", "Ana Ruiz", minutes=5)
        for _ in range(2):
            take("beto", "Beto Paz", minutes=5)
        first, second = collaborator_ranking(self.since)
        self.assertEqual(first.share, Decimal("1"))
        self.assertEqual(second.share, Decimal("0.5"))

    def test_only_orders_finished_inside_the_window_count(self):
        take("ana", "Ana", at=T0 - timedelta(days=3), minutes=5)  # before
        take("ana", "Ana", at=T0, minutes=5)  # inside
        take("ana", "Ana", at=T0 + timedelta(days=3), minutes=5)  # after
        (row,) = collaborator_ranking(T0 - timedelta(days=1), T0 + timedelta(days=1))
        self.assertEqual(row.orders, 1)

    def test_an_order_still_in_preparation_is_in_progress_not_dispatched(self):
        take("ana", "Ana", minutes=5)
        take("ana", "Ana")  # still open
        (row,) = collaborator_ranking(self.since)
        self.assertEqual(row.orders, 1)
        self.assertEqual(row.in_progress, 1)

    def test_the_latest_name_wins_and_nobody_gives_an_empty_list(self):
        take("ana", "Ana", at=T0, minutes=1)
        take("ana", "Ana Ruiz", at=T0 + timedelta(hours=1), minutes=1)
        self.assertEqual(collaborator_ranking(self.since)[0].name, "Ana Ruiz")
        self.assertEqual(collaborator_ranking(T0 + timedelta(days=30)), [])

    def test_limit_keeps_the_top(self):
        for staff in ("a", "b", "c"):
            take(staff, staff.upper(), minutes=1)
        self.assertEqual(len(collaborator_ranking(self.since, limit=2)), 2)


class InitialsTests(TestCase):
    def test_initials_never_come_from_an_id(self):
        self.assertEqual(initials_of("Ana Ruiz"), "AR")
        self.assertEqual(initials_of("  beto  "), "B")
        self.assertEqual(initials_of("Juan Carlos de la Paz"), "JP")
        self.assertEqual(initials_of(""), "?")
