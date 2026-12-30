"""Tests of the cash close: which sales it takes, what it expects and what it keeps.

The rule behind all of them: every sale charged in the store enters exactly one close.
"""

import uuid
from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, models, transaction
from django.test import TestCase
from django.utils import timezone

from cuentas.models import Trabajador
from ventas import corte
from ventas.ejemplo import CLOSES_DAYS, sembrar_cobros, sembrar_cortes
from ventas.models import CashClose, CashMovement, FinalRecordError, PanelOrder
from ventas.tests.support import take


class CloseCase(TestCase):
    def setUp(self):
        # Noon, so that neither an hour before nor one after falls on another day.
        self.now = timezone.localtime().replace(hour=12, minute=0, second=0, microsecond=0)

    def sale(self, total, method="efectivo", *, minutes_ago=30, status="confirmed", **fields):
        order = PanelOrder(
            order_id=uuid.uuid4(),
            status=status,
            channel=fields.pop("channel", "mostrador"),
            delivery_type="pickup",
            payment_method=method,
            currency=fields.pop("currency", "MXN"),
            total_mxn=Decimal(total),
            created_at=self.now - timedelta(minutes=minutes_ago),
            **fields,
        )
        models.Model.save(order, force_insert=True)
        return order

    def change(self, order, status):
        models.QuerySet(PanelOrder).filter(pk=order.pk).update(status=status)

    def expected(self):
        return {one.method: one.amount for one in corte.open_close(self.now).methods}

    def close(self, **values):
        opened = corte.open_close(self.now)
        given = {
            "number": opened.number,
            "seen": [(one.order_id, one.kind) for one in opened.movements],
            "by": "duena",
            "counted": {},
            **values,
        }
        return corte.close(now=self.now, **given)


class WhichSalesTests(CloseCase):
    def test_what_was_charged_in_the_store_is_added_up_by_method(self):
        self.sale("100.00")
        self.sale("50.50")
        self.sale("300.00", "tarjeta", status="delivered")
        self.sale("80.00", "transferencia", channel="whatsapp", status="preparing")

        self.assertEqual(
            self.expected(),
            {
                "efectivo": Decimal("150.50"),
                "tarjeta": Decimal("300.00"),
                "transferencia": Decimal("80.00"),
            },
        )

    def test_what_is_not_paid_or_was_cancelled_does_not_enter(self):
        self.sale("100.00", status="pending", channel="whatsapp")
        self.sale("200.00", status="cancelled")

        self.assertEqual(corte.open_close(self.now).movements, [])

    def test_what_was_paid_online_is_told_apart(self):
        self.sale("500.00", "card", channel="web")
        self.sale("250.00", None, channel="web", status="delivered")
        self.sale("90.00", "card", channel="web", status="cancelled")
        self.sale("40.00", "card", channel="web", minutes_ago=60 * 24)
        self.sale("70.00")

        opened = corte.open_close(self.now)
        self.assertEqual(self.expected()["efectivo"], Decimal("70.00"))
        self.assertEqual((opened.online.sales, opened.online.amount), (2, Decimal("750.00")))

    def test_dollars_in_cash_are_counted_in_dollars(self):
        self.sale(
            "370.00", currency="USD", total_usd=Decimal("20.00"), fx_rate_used=Decimal("18.5")
        )
        self.sale("185.00", "tarjeta", currency="USD", total_usd=Decimal("10.00"))

        self.assertEqual(self.expected()["dolares"], Decimal("20.00"))
        self.assertEqual(self.expected()["tarjeta"], Decimal("185.00"))
        self.assertEqual(corte.open_close(self.now).total, Decimal("555.00"))

    def test_a_sale_without_its_method_is_said_and_not_guessed(self):
        self.sale("90.00", None)

        self.assertEqual(self.expected()[""], Decimal("90.00"))

    def test_the_first_close_starts_with_the_day(self):
        self.sale("100.00", minutes_ago=60 * 24)
        self.sale("40.00")

        self.assertEqual(self.expected()["efectivo"], Decimal("40.00"))


class OnlyOnceTests(CloseCase):
    def test_a_closed_sale_does_not_come_back_and_the_next_one_starts_clean(self):
        self.sale("100.00")
        first = self.close()
        self.sale("30.00", minutes_ago=1)

        self.assertEqual(first.number, 1)
        self.assertEqual(self.expected()["efectivo"], Decimal("30.00"))
        self.assertEqual(self.close().number, 2)
        self.assertEqual(CashMovement.objects.count(), 2)

    def test_a_sale_that_was_paid_after_the_close_enters_the_next_one(self):
        late = self.sale("120.00", "transferencia", channel="whatsapp", status="pending")
        self.sale("10.00")
        self.close()
        self.change(late, "confirmed")

        self.assertEqual(self.expected()["transferencia"], Decimal("120.00"))

    def test_a_sale_charged_while_counting_waits_for_the_next_one(self):
        self.sale("100.00")
        seen = [(one.order_id, one.kind) for one in corte.open_close(self.now).movements]
        self.sale("55.00", minutes_ago=0)

        done = self.close(seen=seen)
        self.assertEqual(done.counts.get(method="efectivo").expected, Decimal("100.00"))
        self.assertEqual(self.expected()["efectivo"], Decimal("55.00"))

    def test_a_closed_sale_that_is_cancelled_comes_back_as_money_returned(self):
        sale = self.sale("100.00", "tarjeta")
        self.close()
        self.change(sale, "cancelled")
        self.sale("300.00", "tarjeta")

        card = next(m for m in corte.open_close(self.now).methods if m.method == "tarjeta")
        self.assertEqual((card.sales, card.returns, card.amount), (1, 1, Decimal("200.00")))
        self.close()
        self.assertEqual(corte.open_close(self.now).movements, [])

    def test_what_was_returned_is_returned_only_once(self):
        sale = self.sale("100.00")
        self.close()
        self.change(sale, "cancelled")
        self.close()
        self.close()

        self.assertEqual(
            sum(one.amount for one in CashMovement.objects.filter(order_id=sale.pk)), Decimal("0")
        )

    def test_the_database_refuses_the_same_sale_in_two_closes(self):
        self.sale("100.00")
        done = self.close()
        again = CashMovement.objects.get()

        with self.assertRaises(IntegrityError), transaction.atomic():
            CashMovement.objects.create(
                close=done,
                order_id=again.order_id,
                kind=again.kind,
                method="efectivo",
                amount=1,
                amount_mxn=1,
            )

    def test_the_same_close_sent_twice_leaves_one(self):
        self.sale("100.00")
        opened = corte.open_close(self.now)
        sent = {
            "number": opened.number,
            "seen": [(one.order_id, one.kind) for one in opened.movements],
        }
        self.close(**sent)

        with self.assertRaises(corte.CloseChangedError):
            self.close(**sent)
        self.assertEqual(CashClose.objects.count(), 1)

    def test_a_sale_cancelled_while_counting_asks_to_look_again(self):
        sale = self.sale("100.00")
        seen = [(one.order_id, one.kind) for one in corte.open_close(self.now).movements]
        self.change(sale, "cancelled")

        with self.assertRaises(corte.CloseChangedError):
            self.close(seen=seen)
        self.assertFalse(CashClose.objects.exists())


class CountTests(CloseCase):
    def test_it_says_what_is_missing_and_what_is_left_over(self):
        self.sale("5200.00")
        self.sale("3200.00", "tarjeta")
        done = self.close(counted={"efectivo": Decimal("5150"), "tarjeta": Decimal("3210")})

        self.assertEqual(done.counts.get(method="efectivo").difference, Decimal("-50.00"))
        self.assertEqual(done.counts.get(method="tarjeta").difference, Decimal("10.00"))
        self.assertEqual(done.difference, Decimal("-40.00"))

    def test_the_cash_of_the_opening_and_what_was_taken_out_count(self):
        self.sale("1000.00")
        done = self.close(
            opening_cash=Decimal("500"),
            cash_out=Decimal("200"),
            cash_out_reason="Hielo",
            counted={"efectivo": Decimal("1300")},
        )

        self.assertEqual(done.counts.get(method="efectivo").expected, Decimal("1300.00"))
        self.assertEqual(done.difference, Decimal("0.00"))

    def test_a_method_that_was_counted_without_any_sale_is_kept(self):
        self.sale("10.00")
        done = self.close(counted={"efectivo": Decimal("10"), "transferencia": Decimal("75")})

        self.assertEqual(done.counts.get(method="transferencia").difference, Decimal("75.00"))

    def test_what_nobody_counted_is_neither_missing_nor_left_over(self):
        self.sale("10.00")
        self.sale("900.00", "transferencia")
        done = self.close(counted={"efectivo": Decimal("10")})

        self.assertIsNone(done.counts.get(method="transferencia").difference)
        self.assertEqual(done.difference, Decimal("0.00"))

    def test_the_next_close_opens_with_the_same_change(self):
        self.close(opening_cash=Decimal("500"))

        self.assertEqual(corte.open_close(self.now).opening_cash, Decimal("500.00"))

    def test_a_close_without_sales_is_kept_too(self):
        done = self.close(opening_cash=Decimal("500"), counted={"efectivo": Decimal("500")})

        self.assertEqual((done.number, done.difference), (1, Decimal("0.00")))

    def test_it_is_neither_changed_nor_erased(self):
        done = self.close()
        done.note = "otra"

        for act in (done.save, done.delete, CashClose.objects.all().delete):
            with self.subTest(act=act.__name__), self.assertRaises(FinalRecordError):
                act()


class SharesTests(CloseCase):
    ANA, LUIS, MARTA = (str(uuid.UUID(int=number)) for number in (1, 2, 3))

    def setUp(self):
        super().setUp()
        for account, name in ((self.ANA, "Ana Ruiz"), (self.LUIS, "Luis Mora")):
            Trabajador.objects.create(account_id=account, name=name)

    def people(self):
        movements = corte.open_close(self.now).movements
        return [
            (one.place, one.name, one.sales, one.amount, one.percent)
            for one in corte.by_person(movements)
        ]

    def test_who_charged_more_goes_first_with_their_part_of_the_total(self):
        self.sale("100.00", staff_ref=self.LUIS)
        self.sale("200.00", staff_ref=self.ANA)
        self.sale("100.00", "tarjeta", staff_ref=self.ANA)

        self.assertEqual(
            self.people(),
            [(1, "Ana Ruiz", 2, Decimal("300.00"), 75), (2, "Luis Mora", 1, Decimal("100.00"), 25)],
        )

    def test_the_same_amount_shares_the_place_and_the_next_one_is_skipped(self):
        self.sale("100.00", staff_ref=self.LUIS)
        self.sale("100.00", staff_ref=self.ANA)
        self.sale("50.00", staff_ref=self.MARTA)

        self.assertEqual([one[0] for one in self.people()], [1, 1, 3])

    def test_whoever_is_not_in_the_team_is_the_administration(self):
        self.sale("100.00", staff_ref="algo que no es una cuenta")
        self.sale("50.00")

        self.assertEqual(self.people(), [(1, "Administración", 2, Decimal("150.00"), 100)])

    def test_who_has_no_account_keeps_the_name_they_prepared_an_order_with(self):
        take("mostrador-2", "Marta Salinas")
        self.sale("100.00", staff_ref="mostrador-2")

        self.assertEqual(self.people()[0][1], "Marta Salinas")

    def test_a_return_is_taken_from_whoever_charged_it(self):
        sale = self.sale("100.00", staff_ref=self.ANA)
        self.close()
        self.change(sale, "cancelled")
        self.sale("300.00", staff_ref=self.ANA)

        self.assertEqual(self.people(), [(1, "Ana Ruiz", 1, Decimal("200.00"), 100)])

    def test_dollars_count_in_pesos_next_to_the_other_ways_of_paying(self):
        self.sale("300.00", currency="USD", total_usd=Decimal("16.00"))
        self.sale("700.00", "tarjeta")

        ways = corte.by_way(corte.open_close(self.now).movements)
        self.assertEqual(
            [(one.name, one.percent) for one in ways],
            [("Terminal", 70), ("Dólares en efectivo", 30)],
        )


class HistoryTests(CloseCase):
    def days(self, *sold):
        """A close for each pair of days ago and total, the oldest first."""
        today = self.now
        for days_ago, total in sold:
            self.now = today - timedelta(days=days_ago)
            self.sale(total)
            self.close(counted={"efectivo": Decimal(total)})
        self.now = today

    def test_each_close_is_compared_with_the_four_before_it_of_the_same_day_of_the_week(self):
        self.days(
            (35, "9000"), (28, "100"), (21, "200"), (14, "300"), (8, "7000"), (7, "400"), (0, "500")
        )

        last = corte.history()[0]
        self.assertEqual((last.sold, last.usual), (Decimal("500"), Decimal("250")))
        self.assertEqual(last.compared, 100)

    def test_the_list_asks_the_database_twice_however_long_it_is(self):
        self.days((3, "100"), (2, "200"), (1, "300"))

        with self.assertNumQueries(2):
            self.assertEqual([one.difference for one in corte.history()], [Decimal("0")] * 3)

    def test_the_first_one_of_its_day_has_nothing_to_be_compared_with(self):
        self.days((1, "100"), (0, "500"))

        self.assertEqual([one.usual for one in corte.history()], [None, None])
        self.assertEqual([one.compared for one in corte.history()], [None, None])

    def test_a_close_without_sales_sold_nothing(self):
        self.close()

        self.assertEqual(corte.history()[0].sold, Decimal("0"))

    def test_what_is_open_knows_what_a_day_like_today_sells(self):
        self.days((14, "300"), (7, "500"), (1, "9000"))

        self.assertEqual(corte.usual_of(self.now), Decimal("400"))
        self.assertEqual(corte.usual_of(self.now, before=2), Decimal("300"))
        self.assertIsNone(corte.usual_of(self.now + timedelta(days=2)))


class ExampleStoreTests(CloseCase):
    def test_the_invented_sales_get_their_payment_and_the_real_tickets_keep_theirs(self):
        invented = [self.sale("100.00", status="delivered") for _ in range(40)]
        real = self.sale("50.00", "tarjeta", status="delivered", staff_ref="duena")
        sembrar_cobros()
        first = dict(PanelOrder.objects.values_list("pk", "payment_method"))
        sembrar_cobros()

        self.assertEqual(dict(PanelOrder.objects.values_list("pk", "payment_method")), first)
        self.assertEqual(first[real.pk], "tarjeta")
        self.assertGreater(len({first[one.pk] for one in invented}), 1)

    def test_every_day_until_yesterday_is_closed_once(self):
        for days in (1, 2, 2, 30):
            self.sale("100.00", minutes_ago=60 * 24 * days)
        self.sale("70.00")
        sembrar_cortes(self.now)
        sembrar_cortes(self.now)

        self.assertEqual(CashClose.objects.count(), CLOSES_DAYS)
        self.assertEqual(CashMovement.objects.count(), 4)
        self.assertEqual(self.expected()["efectivo"], Decimal("70.00"))
