"""Collaborators on the board: who is dispatching each order, and the ranking of the team.

`pedido_mover` records the dispatch only after the store accepted the move. The board draws the
assignee on each card and a ranking of the collaborators, in a window of today, 7 days or 30 days.
"""

import datetime
import uuid
from decimal import Decimal
from unittest import mock

from django.db import models
from django.urls import reverse
from django.utils import timezone

from ventas.models import OrderAssignment, claim_order, finish_order
from ventas.services import GatewayError
from ventas.tests.support import SalesTestCase
from ventas.tests.test_dashboard import make_order
from ventas.tests.test_tablero_isla import WithViteManifest, board_data


def with_lines(order, kilos=("1.500", "0.750")):
    order.lines = [{"product_name": f"Corte {n}", "quantity_kg": k} for n, k in enumerate(kilos)]
    models.Model.save(order, update_fields=["lines"])
    return order


def take(staff, name, *, lines=1, kilos="1.000", minutes=30, hours_ago=1):
    """An order that `staff` took and finished `hours_ago` hours ago, in `minutes` minutes."""
    start = timezone.now() - datetime.timedelta(hours=hours_ago, minutes=minutes)
    order_id = uuid.uuid4()
    claim_order(
        order_id, staff, staff_name=name, lines_count=lines, kilos=Decimal(kilos), now=start
    )
    finish_order(order_id, now=start + datetime.timedelta(minutes=minutes))
    return order_id


class MoveRecordsTheDispatchTests(WithViteManifest, SalesTestCase):
    def move(self, order, status):
        return self.client.post(reverse("orders:mover", args=[order.pk]), {"status": status})

    def test_moving_to_preparing_claims_the_order_for_the_signed_in_staff(self):
        order = with_lines(make_order("confirmed"))

        response = self.move(order, "preparing")

        self.assertEqual(response.status_code, 302)
        row = OrderAssignment.objects.get(order_id=order.pk)
        self.assertEqual(row.staff_ref, str(self.admin_id))
        self.assertEqual(row.lines_count, 2)
        self.assertEqual(row.kilos, Decimal("2.250"))
        self.assertIsNone(row.finished_at)
        # The session holds no display name: nothing is invented.
        self.assertEqual(row.staff_name, "")

    def test_a_refused_move_claims_nothing(self):
        order = make_order("confirmed")

        response = self.move(order, "ready")

        self.assertIn(response.status_code, (409, 422))
        self.assertFalse(OrderAssignment.objects.exists())

    def test_a_move_the_store_fails_claims_nothing(self):
        order = make_order("confirmed")
        self.gateway.errors["set_order_status"] = GatewayError("invalid_transition")

        self.move(order, "preparing")

        self.assertFalse(OrderAssignment.objects.exists())

    def test_marking_it_ready_finishes_the_assignment(self):
        order = make_order("preparing")
        claim_order(order.pk, "ana", staff_name="Ana Ruiz")

        self.move(order, "ready")

        self.assertIsNotNone(OrderAssignment.objects.get(order_id=order.pk).finished_at)

    def test_delivering_finishes_the_assignment_too(self):
        order = make_order("ready")
        claim_order(order.pk, "ana", staff_name="Ana Ruiz")

        self.move(order, "delivered")

        self.assertIsNotNone(OrderAssignment.objects.get(order_id=order.pk).finished_at)

    def test_taking_an_order_back_before_preparing_releases_it(self):
        order = make_order("preparing")
        claim_order(order.pk, "ana", staff_name="Ana Ruiz")
        # The double has no way back, so the store's answer is not what this test is about:
        # a release is asked for whenever an accepted move lands on confirmed, cancelled or pending.
        with (
            mock.patch("ventas.views.tablero.release_order") as release,
            mock.patch.object(self.gateway, "set_order_status", return_value="confirmed"),
            mock.patch("ventas.views.tablero.domain.allowed_moves", return_value=("confirmed",)),
        ):
            self.move(order, "confirmed")
        release.assert_called_once_with(order.pk)

    def test_a_failure_of_the_bookkeeping_never_hides_the_move(self):
        order = make_order("confirmed")

        with (
            mock.patch("ventas.views.tablero.claim_order", side_effect=RuntimeError("boom")),
            self.assertLogs("ventas.views.tablero", level="ERROR"),
        ):
            response = self.move(order, "preparing")

        self.assertEqual(response.status_code, 302)
        self.assertEqual([move[1] for move in self.gateway.moves], ["preparing"])


class AssigneeOnTheCardTests(WithViteManifest, SalesTestCase):
    def test_the_card_shows_who_is_dispatching_in_the_page_and_in_the_island_data(self):
        order = make_order("preparing", name="Cliente Uno")
        claim_order(order.pk, "ana", staff_name="Ana Ruiz")
        other = make_order("confirmed", name="Cliente Dos")

        html = self.client.get(reverse("orders:board")).content.decode()

        self.assertIn("data-assignee", html)
        self.assertIn("Ana Ruiz", html)
        cards = {
            card["id"]: card for column in board_data(html)["columns"] for card in column["orders"]
        }
        self.assertEqual(cards[str(order.pk)]["assignee"], {"name": "Ana Ruiz", "initials": "AR"})
        self.assertIsNone(cards[str(other.pk)]["assignee"])

    def test_an_assignee_without_a_name_shows_a_question_mark(self):
        order = make_order("preparing")
        claim_order(order.pk, "ana", staff_name="")

        html = self.client.get(reverse("orders:board")).content.decode()

        card = board_data(html)["columns"][1]["orders"][0]
        self.assertEqual(card["assignee"], {"name": "", "initials": "?"})
