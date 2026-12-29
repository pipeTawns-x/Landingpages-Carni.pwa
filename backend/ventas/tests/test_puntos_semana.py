"""A sale at the counter earns at the level of the week, as online orders and «Mi cuenta» do."""

import uuid
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.db import models
from django.test import TestCase

from cuentas.nivel import gastado_en_la_semana, semana
from ventas import loyalty
from ventas.models import LoyaltyTier, OrderAccount, PanelOrder, PhonePoints
from ventas.puntos_telefono import award_phone_points
from ventas.tests.test_puntos_telefono import ACCOUNT, PHONE, FakeGateway, seed_program


def before_this_week():
    return semana()[0] - timedelta(seconds=1)


class OnlineAwardTests(TestCase):
    """The database does not see the counter sales of an account: Django sends them."""

    def online_order(self, total, account=ACCOUNT):
        order_id = uuid.uuid4()
        order = PanelOrder(
            order_id=order_id,
            status="delivered",
            channel="web",
            delivery_type="pickup",
            currency="MXN",
            total_mxn=Decimal(total),
            created_at=semana()[0],
        )
        models.Model.save(order, force_insert=True)
        if account is not None:
            row = OrderAccount(order_id=order_id, account_id=account)
            models.Model.save(row, force_insert=True)
        return order_id

    def counter_sale(self, total, at):
        PhonePoints.objects.create(
            phone=PHONE,
            order_id=uuid.uuid4(),
            order_total=Decimal(total),
            points=1,
            status=PhonePoints.Status.CREDITED,
            account_id=ACCOUNT,
            credited_at=at,
            created_at=at,
        )

    def test_an_online_award_carries_what_was_bought_at_the_counter_that_week(self):
        self.counter_sale("4000.00", semana()[0])
        self.counter_sale("900.00", before_this_week())
        order_id = self.online_order("2000.00")
        gateway = mock.Mock()

        loyalty.award(order_id, "s", gateway=gateway)

        gateway.award_order_points.assert_called_once_with(order_id, "s", Decimal("4000.00"))
        # And it is the same spend «Mi cuenta» shows.
        self.assertEqual(gastado_en_la_semana(ACCOUNT), Decimal("6000.00"))

    def test_an_order_without_an_account_carries_nothing(self):
        self.counter_sale("4000.00", semana()[0])
        order_id = self.online_order("2000.00", account=None)
        gateway = mock.Mock()

        loyalty.award(order_id, "s", gateway=gateway)

        gateway.award_order_points.assert_called_once_with(order_id, "s", Decimal("0.00"))


class CounterLevelTests(TestCase):
    def setUp(self):
        seed_program(pct="1.00")
        for number, spend in ((2, "5000"), (3, "10000")):
            tier = LoyaltyTier(
                id=number,
                name=f"Nivel {number}",
                min_spend_mxn=Decimal(spend),
                earn_pct=Decimal(number),
            )
            models.Model.save(tier, force_insert=True)

    def earlier_sale(self, total, at):
        PhonePoints.objects.create(
            phone=PHONE, order_id=uuid.uuid4(), order_total=Decimal(total), points=1, created_at=at
        )

    def sell(self, **kwargs):
        return award_phone_points(uuid.uuid4(), PHONE, Decimal("1000.00"), staff_ref="s", **kwargs)

    def test_what_the_phone_bought_last_week_no_longer_lifts_the_level(self):
        self.earlier_sale("20000.00", before_this_week())

        self.assertEqual(self.sell().points, 10)

    def test_what_it_bought_this_week_does(self):
        self.earlier_sale("5000.00", semana()[0])

        self.assertEqual(self.sell().points, 20)

    def test_the_online_orders_delivered_this_week_count_for_the_account(self):
        for at, total in ((semana()[0], "10000.00"), (before_this_week(), "99000.00")):
            order_id = uuid.uuid4()
            order = PanelOrder(
                order_id=order_id,
                status="delivered",
                channel="web",
                delivery_type="pickup",
                currency="MXN",
                total_mxn=Decimal(total),
                created_at=at,
            )
            models.Model.save(order, force_insert=True)
            models.Model.save(
                OrderAccount(order_id=order_id, account_id=ACCOUNT), force_insert=True
            )

        result = self.sell(gateway=FakeGateway(), find_account=lambda phone: ACCOUNT)

        self.assertEqual((result.outcome, result.points), ("credited_to_account", 30))
