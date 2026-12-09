"""`with_labels` gives each order of the board how long it has been in its stage, in one unit.

Django joins the number and the unit with a no-break space, so the expected texts carry one."""

import uuid
from datetime import timedelta
from decimal import Decimal

from django.test import SimpleTestCase
from django.utils import timezone

from ventas.models import PanelOrder
from ventas.views.comun import with_labels


def order(status, *, updated=None, ready=None, paid=timedelta(days=3)):
    """An order in memory (nothing is written): paid `paid` ago, in its stage since `updated`."""
    now = timezone.now()
    return PanelOrder(
        order_id=uuid.uuid4(),
        status=status,
        channel="web",
        delivery_type="pickup",
        currency="MXN",
        total_mxn=Decimal("100.00"),
        created_at=now - paid,
        updated_at=None if updated is None else now - updated,
        ready_at=None if ready is None else now - ready,
        lines=[],
    )


class StageAgoTests(SimpleTestCase):
    def test_a_day_and_an_hour_read_as_one_day(self):
        labelled = with_labels(order("preparing", updated=timedelta(days=1, hours=1)))

        self.assertEqual(labelled.stage_ago, "1\xa0día")

    def test_it_uses_the_largest_unit_only(self):
        for stage, expected in (
            (timedelta(minutes=25), "25\xa0minutos"),
            (timedelta(hours=2, minutes=30), "2\xa0horas"),
            (timedelta(days=2, hours=5), "2\xa0días"),
        ):
            with self.subTest(stage=stage):
                self.assertEqual(with_labels(order("preparing", updated=stage)).stage_ago, expected)

    def test_a_ready_order_counts_from_the_moment_it_was_ready(self):
        labelled = with_labels(
            order("ready", updated=timedelta(minutes=5), ready=timedelta(hours=2, minutes=10))
        )

        self.assertEqual(labelled.stage_ago, "2\xa0horas")

    def test_a_ready_order_without_the_moment_counts_from_its_last_change(self):
        labelled = with_labels(order("ready", updated=timedelta(hours=4, minutes=1)))

        self.assertEqual(labelled.stage_ago, "4\xa0horas")

    def test_an_order_with_no_stage_time_has_an_empty_text(self):
        self.assertEqual(with_labels(order("preparing")).stage_ago, "")

    def test_the_time_since_it_was_paid_is_untouched(self):
        self.assertEqual(
            with_labels(order("preparing", updated=timedelta(hours=1))).paid_ago, "3\xa0días"
        )
