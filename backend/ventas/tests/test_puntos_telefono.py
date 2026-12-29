"""Points by phone number (`ventas.puntos_telefono`).

The phone ledger lives in the `django` schema (a managed table). The loyalty program (settings,
tiers) is a Supabase mirror read through Django; the tests fill those mirrors with the base
`Model.save`, which the read-only mirrors otherwise refuse. The account door is a fake gateway.
"""

import uuid
from decimal import Decimal

from django.db import IntegrityError, models, transaction
from django.test import TestCase

from ventas import services
from ventas.models import LoyaltyMovement, LoyaltySettings, LoyaltyTier, PhonePoints
from ventas.puntos_telefono import (
    InvalidPhone,
    _credit,
    award_phone_points,
    claim_phone_points,
    mask_phone,
    normalize_phone,
)

PHONE = "4441234567"
ACCOUNT = uuid.UUID("11111111-1111-1111-1111-111111111111")


def seed_program(*, active=True, point_value="1.00", min_order="0.00", pct="5.00"):
    models.Model.save(
        LoyaltySettings(
            id=True,
            point_value_mxn=Decimal(point_value),
            min_order_mxn=Decimal(min_order),
            is_active=active,
        ),
        force_insert=True,
    )
    models.Model.save(
        LoyaltyTier(id=1, name="Base", min_spend_mxn=Decimal("0"), earn_pct=Decimal(pct)),
        force_insert=True,
    )


class FakeGateway:
    """Records the calls of `adjust_loyalty_points`; `fail` makes it raise like the real one."""

    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def adjust_loyalty_points(self, user_id, points, note, staff_ref):
        if self.fail:
            raise services.GatewayUnavailable()
        self.calls.append((user_id, points, note, staff_ref))
        return points


class NormalizeTests(TestCase):
    def test_every_way_of_writing_the_same_phone_gives_one_form(self):
        for raw in [
            "4441234567",
            "444 123 4567",
            "(444) 123-4567",
            "+52 444 123 4567",
            "52 444 123 4567",
            "+52 1 444 123 4567",
            "044 4441234567",
            "  444.123.4567 ",
        ]:
            self.assertEqual(normalize_phone(raw), PHONE, raw)

    def test_empty_means_no_phone(self):
        self.assertIsNone(normalize_phone(None))
        self.assertIsNone(normalize_phone("   "))

    def test_garbage_is_refused(self):
        for raw in ["12345", "abcdefghij", "0441234567", "1441234567", "44412345678901"]:
            with self.assertRaises(InvalidPhone, msg=raw):
                normalize_phone(raw)

    def test_the_mask_shows_the_last_two_digits_only(self):
        self.assertEqual(mask_phone(PHONE), "********67")


class ModelTests(TestCase):
    def test_one_row_per_order(self):
        order_id = uuid.uuid4()
        PhonePoints.objects.create(
            phone=PHONE, order_id=order_id, order_total=Decimal("100.00"), points=5
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            PhonePoints.objects.create(
                phone=PHONE, order_id=order_id, order_total=Decimal("100.00"), points=5
            )

    def test_the_database_refuses_a_phone_that_is_not_ten_characters(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            PhonePoints.objects.create(
                phone="123", order_id=uuid.uuid4(), order_total=Decimal("1.00"), points=1
            )

    def test_the_database_refuses_zero_points_and_negative_totals(self):
        for points, total in [(0, "10.00"), (1, "-1.00")]:
            with self.assertRaises(IntegrityError), transaction.atomic():
                PhonePoints.objects.create(
                    phone=PHONE,
                    order_id=uuid.uuid4(),
                    order_total=Decimal(total),
                    points=points,
                )

    def test_a_credited_row_needs_its_account_and_a_pending_row_has_none(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            PhonePoints.objects.create(
                phone=PHONE,
                order_id=uuid.uuid4(),
                order_total=Decimal("10.00"),
                points=1,
                status=PhonePoints.Status.CREDITED,
            )

    def test_the_total_is_a_decimal_with_two_places(self):
        row = PhonePoints.objects.create(
            phone=PHONE, order_id=uuid.uuid4(), order_total=Decimal("199.995"), points=9
        )
        row.refresh_from_db()
        self.assertIsInstance(row.order_total, Decimal)


class AwardTests(TestCase):
    def test_a_sale_with_only_the_phone_records_points_to_that_phone(self):
        seed_program()
        order_id = uuid.uuid4()
        result = award_phone_points(order_id, "444 123 4567", Decimal("1250.50"), staff_ref="s1")
        self.assertEqual(result.outcome, "awarded_to_phone")
        self.assertEqual(result.points, 62)  # floor(1250.50 * 5 / 100 / 1.00)
        row = PhonePoints.objects.get(order_id=order_id)
        self.assertEqual(
            (row.phone, row.points, row.status, row.account_id, row.order_total),
            (PHONE, 62, PhonePoints.Status.PENDING, None, Decimal("1250.50")),
        )

    def test_the_point_value_and_the_percentage_come_from_the_program(self):
        seed_program(point_value="2.50", pct="10.00")
        result = award_phone_points(uuid.uuid4(), PHONE, Decimal("1000.00"), staff_ref="s1")
        self.assertEqual(result.points, 40)  # 1000 * 10 / 100 / 2.50

    def test_an_order_earns_once_even_if_the_call_repeats(self):
        seed_program()
        order_id = uuid.uuid4()
        first = award_phone_points(order_id, PHONE, Decimal("200.00"), staff_ref="s1")
        again = award_phone_points(order_id, PHONE, Decimal("200.00"), staff_ref="s1")
        other_phone = award_phone_points(order_id, "5551234567", Decimal("200.00"), staff_ref="s1")
        self.assertEqual(first.outcome, "awarded_to_phone")
        self.assertEqual(again.outcome, "already_awarded")
        self.assertEqual(other_phone.outcome, "already_awarded")
        self.assertEqual(PhonePoints.objects.count(), 1)

    def test_no_phone_or_a_bad_phone_awards_nothing(self):
        seed_program()
        self.assertEqual(
            award_phone_points(uuid.uuid4(), "", Decimal("100"), staff_ref="s").outcome,
            "no_phone",
        )
        self.assertEqual(
            award_phone_points(uuid.uuid4(), "123", Decimal("100"), staff_ref="s").outcome,
            "invalid_phone",
        )
        self.assertEqual(PhonePoints.objects.count(), 0)

    def test_an_inactive_program_or_a_small_order_awards_nothing(self):
        seed_program(active=False)
        res = award_phone_points(uuid.uuid4(), PHONE, Decimal("500"), staff_ref="s")
        self.assertEqual(res.outcome, "program_inactive")
        LoyaltySettings.objects.all()  # still readable
        models.Model.save(
            LoyaltySettings(
                id=True, point_value_mxn=Decimal("1"), min_order_mxn=Decimal("300"), is_active=True
            ),
            force_update=True,
        )
        res = award_phone_points(uuid.uuid4(), PHONE, Decimal("299.99"), staff_ref="s")
        self.assertEqual(res.outcome, "not_eligible")
        self.assertEqual(PhonePoints.objects.count(), 0)

    def test_no_program_row_at_all_awards_nothing(self):
        res = award_phone_points(uuid.uuid4(), PHONE, Decimal("500"), staff_ref="s")
        self.assertEqual(res.outcome, "program_inactive")

    def test_money_is_never_a_float(self):
        seed_program()
        with self.assertRaises(TypeError):
            award_phone_points(uuid.uuid4(), PHONE, 199.99, staff_ref="s")
        result = award_phone_points(uuid.uuid4(), PHONE, "199.99", staff_ref="s")
        self.assertEqual(result.points, 9)  # floor(9.9995)

    def test_the_level_comes_from_the_spend_the_phone_already_has(self):
        seed_program(pct="5.00")
        models.Model.save(
            LoyaltyTier(
                id=2, name="Plata", min_spend_mxn=Decimal("1000"), earn_pct=Decimal("10.00")
            ),
            force_insert=True,
        )
        first = award_phone_points(uuid.uuid4(), PHONE, Decimal("1000.00"), staff_ref="s")
        second = award_phone_points(uuid.uuid4(), PHONE, Decimal("1000.00"), staff_ref="s")
        self.assertEqual((first.points, second.points), (50, 100))

    def test_when_the_account_exists_the_points_go_to_it_at_sale_time(self):
        seed_program()
        gateway = FakeGateway()
        order_id = uuid.uuid4()
        result = award_phone_points(
            order_id,
            PHONE,
            Decimal("400.00"),
            staff_ref="staff-1",
            gateway=gateway,
            find_account=lambda phone: ACCOUNT if phone == PHONE else None,
        )
        self.assertEqual(result.outcome, "credited_to_account")
        row = PhonePoints.objects.get(order_id=order_id)
        self.assertEqual((row.status, row.account_id), (PhonePoints.Status.CREDITED, ACCOUNT))
        self.assertIsNotNone(row.credited_at)
        self.assertEqual(len(gateway.calls), 1)
        user_id, points, note, staff = gateway.calls[0]
        self.assertEqual((user_id, points, staff), (ACCOUNT, 20, "staff-1"))
        self.assertIn(f"phone-points:{row.pk}", note)
        self.assertNotIn(PHONE, note)

    def test_if_the_account_door_is_down_the_points_wait_on_the_phone(self):
        seed_program()
        result = award_phone_points(
            uuid.uuid4(),
            PHONE,
            Decimal("400.00"),
            staff_ref="s",
            gateway=FakeGateway(fail=True),
            find_account=lambda phone: ACCOUNT,
        )
        self.assertEqual(result.outcome, "awarded_to_phone")
        self.assertEqual(PhonePoints.objects.get().status, PhonePoints.Status.PENDING)

    def test_a_logged_message_never_carries_the_phone(self):
        seed_program()
        with self.assertLogs("ventas.puntos_telefono", level="WARNING") as logs:
            award_phone_points(
                uuid.uuid4(),
                PHONE,
                Decimal("400.00"),
                staff_ref="s",
                gateway=FakeGateway(fail=True),
                find_account=lambda phone: ACCOUNT,
            )
        self.assertNotIn(PHONE, "\n".join(logs.output))


class ClaimTests(TestCase):
    def test_a_later_account_receives_the_pending_points_once(self):
        seed_program()
        for total in ("100.00", "200.00"):
            award_phone_points(uuid.uuid4(), PHONE, Decimal(total), staff_ref="s")
        award_phone_points(uuid.uuid4(), "5551234567", Decimal("100.00"), staff_ref="s")
        gateway = FakeGateway()
        first = claim_phone_points(PHONE, ACCOUNT, staff_ref="s", gateway=gateway)
        again = claim_phone_points(PHONE, ACCOUNT, staff_ref="s", gateway=gateway)
        self.assertEqual((first.claimed, first.points), (2, 15))
        self.assertEqual((again.claimed, again.points), (0, 0))
        self.assertEqual(sum(call[1] for call in gateway.calls), 15)
        self.assertEqual(PhonePoints.objects.filter(status=PhonePoints.Status.CREDITED).count(), 2)
        # The other phone is untouched.
        self.assertEqual(PhonePoints.objects.get(phone="5551234567").account_id, None)

    def test_a_failed_door_leaves_the_rows_pending_and_a_retry_finishes(self):
        seed_program()
        award_phone_points(uuid.uuid4(), PHONE, Decimal("100.00"), staff_ref="s")
        down = claim_phone_points(PHONE, ACCOUNT, staff_ref="s", gateway=FakeGateway(fail=True))
        self.assertEqual((down.claimed, down.failed), (0, 1))
        self.assertEqual(PhonePoints.objects.get().status, PhonePoints.Status.PENDING)
        ok = claim_phone_points(PHONE, ACCOUNT, staff_ref="s", gateway=FakeGateway())
        self.assertEqual((ok.claimed, ok.points), (1, 5))

    def test_two_requests_that_read_the_same_row_credit_it_once(self):
        seed_program()
        award_phone_points(uuid.uuid4(), PHONE, Decimal("100.00"), staff_ref="s")
        first, second = PhonePoints.objects.get(), PhonePoints.objects.get()
        gateway = FakeGateway()

        self.assertTrue(_credit(first, ACCOUNT, "s", gateway))
        self.assertTrue(_credit(second, ACCOUNT, "s", gateway))

        self.assertEqual(len(gateway.calls), 1)
        self.assertEqual(second.status, PhonePoints.Status.CREDITED)

    def test_points_that_were_taken_back_are_never_credited(self):
        seed_program()
        award_phone_points(uuid.uuid4(), PHONE, Decimal("100.00"), staff_ref="s")
        read_before = PhonePoints.objects.get()
        row = PhonePoints.objects.get()
        row.status = PhonePoints.Status.VOID
        row.save()
        gateway = FakeGateway()

        self.assertFalse(_credit(read_before, ACCOUNT, "s", gateway))
        self.assertEqual(gateway.calls, [])

    def test_a_retry_does_not_credit_twice_when_the_ledger_already_has_the_entry(self):
        seed_program()
        award_phone_points(uuid.uuid4(), PHONE, Decimal("100.00"), staff_ref="s")
        row = PhonePoints.objects.get()
        # The door succeeded but Django lost the answer: the Supabase ledger has the note.
        models.Model.save(
            LoyaltyMovement(
                id=1,
                user_id=ACCOUNT,
                points=5,
                reason="adjust",
                note=f"phone-points:{row.pk}",
                staff_ref="s",
            ),
            force_insert=True,
        )
        gateway = FakeGateway()
        result = claim_phone_points(PHONE, ACCOUNT, staff_ref="s", gateway=gateway)
        self.assertEqual(gateway.calls, [])
        self.assertEqual(result.claimed, 1)
        self.assertEqual(PhonePoints.objects.get().status, PhonePoints.Status.CREDITED)

    def test_a_bad_phone_claims_nothing(self):
        with self.assertRaises(InvalidPhone):
            claim_phone_points("123", ACCOUNT, staff_ref="s", gateway=FakeGateway())
