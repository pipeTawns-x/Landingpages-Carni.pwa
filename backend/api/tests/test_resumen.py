"""`GET /api/v1/cuenta/resumen/`: this week and its level, the favourites and month by month."""

import uuid
from datetime import timedelta
from decimal import Decimal

from django.db import connection, models
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from api.tests.test_cuenta import ACCOUNT_URL, make_account, save_row, with_key
from cuentas.nivel import semana
from ventas.models import LoyaltyTier, OrderAccount, OrderPayment, PanelOrder, PhonePoints
from ventas.tests.support import make_store

URL = "/api/v1/cuenta/resumen/"
ANA = uuid.UUID("00000000-0000-4000-8000-00000000a001")
CARLA = uuid.UUID("00000000-0000-4000-8000-00000000a002")


def make_tiers():
    for number, spend in enumerate(("0", "5000", "10000"), start=1):
        save_row(
            LoyaltyTier(
                id=number,
                name=f"Nivel {number}",
                min_spend_mxn=Decimal(spend),
                earn_pct=Decimal(number),
            )
        )


def line(product, name, *, kilos=None, pieces=None, subtotal="100.00"):
    return {
        "product_id": product,
        "product_name": name,
        "sale_mode": "pieces" if pieces else "weight",
        "quantity_kg": None if pieces else kilos or "1.000",
        "pieces": pieces,
        "subtotal": subtotal,
    }


def buy(account, total="100.00", *, at=None, status="delivered", lines=(), counter=False):
    """One purchase of `account`: online, or at the counter and credited to it."""
    order_id = uuid.uuid4()
    at = at or semana()[0] + timedelta(minutes=1)
    save_row(
        PanelOrder(
            order_id=order_id,
            status=status,
            channel="mostrador" if counter else "web",
            delivery_type="pickup",
            currency="MXN",
            total_mxn=Decimal(total),
            created_at=at,
            lines=list(lines),
        )
    )
    if counter:
        PhonePoints.objects.create(
            phone="4441234567",
            order_id=order_id,
            order_total=Decimal(total),
            points=1,
            status=PhonePoints.Status.CREDITED,
            account_id=account,
            credited_at=at,
            created_at=at,
        )
    else:
        save_row(OrderAccount(order_id=order_id, account_id=account))
    return order_id


def give_back(order_id):
    save_row(OrderPayment(order_id=order_id, amount_minor=100, currency="mxn", status="refunded"))


class ResumenCase(TestCase):
    def setUp(self):
        make_account(ANA, "Ana Ruiz")
        make_account(CARLA, "Carla Gómez", masked="********22")
        make_tiers()
        self.ana = with_key(ANA)

    def ask(self):
        response = self.ana.get(URL)
        self.assertEqual(response.status_code, 200)
        return response.json()


class WeekTests(ResumenCase):
    def test_a_new_account_is_at_level_1_with_nothing_yet(self):
        answer = self.ask()

        monday = timezone.localdate(semana()[0])
        self.assertEqual(
            answer,
            {
                "semana": {
                    "gastado": "0.00",
                    "nivel": "Nivel 1",
                    "siguiente": {"nombre": "Nivel 2", "desde": "5000.00", "falta": "5000.00"},
                    "termina": (monday + timedelta(days=6)).isoformat(),
                },
                "favoritos": [],
                "meses": [],
            },
        )

    def test_the_week_counts_what_was_delivered_and_what_was_paid_at_the_counter(self):
        monday = semana()[0]
        buy(ANA, "3000.00", at=monday)
        buy(ANA, "2500.00", counter=True, status="confirmed")
        # None of these count.
        buy(ANA, "9000.00", at=monday - timedelta(seconds=1))
        buy(ANA, "9000.00", status="ready")
        buy(ANA, "9000.00", status="cancelled")
        buy(ANA, "9000.00", counter=True, status="cancelled")
        give_back(buy(ANA, "9000.00"))
        buy(CARLA, "9000.00")

        week = self.ask()["semana"]

        self.assertEqual(week["gastado"], "5500.00")
        self.assertEqual(week["nivel"], "Nivel 2")
        self.assertEqual(
            week["siguiente"], {"nombre": "Nivel 3", "desde": "10000.00", "falta": "4500.00"}
        )

    def test_at_the_top_level_there_is_no_next_one(self):
        buy(ANA, "10000.00")

        week = self.ask()["semana"]

        self.assertEqual((week["nivel"], week["siguiente"]), ("Nivel 3", None))

    def test_without_levels_there_is_none_to_say(self):
        models.QuerySet(LoyaltyTier).delete()

        week = self.ask()["semana"]

        self.assertEqual((week["nivel"], week["siguiente"]), (None, None))

    def test_the_account_says_the_same_level_as_the_summary(self):
        buy(ANA, "6000.00", counter=True, status="confirmed")

        self.assertEqual(self.ana.get(ACCOUNT_URL).json()["nivel"], "Nivel 2")
        self.assertEqual(self.ask()["semana"]["nivel"], "Nivel 2")


class FavouriteTests(ResumenCase):
    def test_what_i_take_most_with_how_many_times_and_how_much(self):
        store = make_store()
        steak, mince = store["bistec"].pk, store["molida"].pk
        buy(ANA, lines=[line(steak, "Bistec", kilos="1.500"), line(None, "Chorizo", pieces=1)])
        buy(ANA, lines=[line(steak, "Bistec", kilos="3.000")], counter=True, status="confirmed")
        buy(ANA, lines=[line(mince, "Molida", kilos="0.500"), line(None, "Chorizo", pieces=2)])
        buy(ANA, status="cancelled", lines=[line(mince, "Molida", kilos="9.000")])
        buy(ANA, status="pending", lines=[line(mince, "Molida", kilos="9.000")])
        give_back(buy(ANA, lines=[line(mince, "Molida", kilos="9.000")]))
        buy(CARLA, lines=[line(mince, "Molida", kilos="9.000")])

        favourites = self.ask()["favoritos"]

        self.assertEqual(
            favourites,
            [
                {
                    "producto": steak,
                    "nombre": "Bistec",
                    "veces": 2,
                    "cantidad": "4.5",
                    "unidad": "kg",
                    "url": f"/productos/{steak}/",
                },
                {
                    "producto": None,
                    "nombre": "Chorizo",
                    "veces": 2,
                    "cantidad": "3",
                    "unidad": "piezas",
                    "url": "",
                },
                {
                    "producto": mince,
                    "nombre": "Molida",
                    "veces": 1,
                    "cantidad": "0.5",
                    "unidad": "kg",
                    "url": f"/productos/{mince}/",
                },
            ],
        )

    def test_five_at_most_and_what_is_no_longer_sold_has_no_link(self):
        store = make_store()
        store["molida"].is_active = False
        store["molida"].save(update_fields=["is_active"])
        others = [line(None, f"C{i}") for i in "abcde"]
        buy(ANA, lines=[line(store["molida"].pk, "Molida", kilos="9.000"), *others])

        favourites = self.ask()["favoritos"]

        self.assertEqual(len(favourites), 5)
        gone = [row for row in favourites if row["nombre"] == "Molida"]
        self.assertEqual([(row["producto"], row["url"]) for row in gone], [(None, "")])

    def test_one_piece_is_said_in_singular(self):
        buy(ANA, lines=[line(None, "Chorizo", pieces=1)])

        self.assertEqual(self.ask()["favoritos"][0]["unidad"], "pieza")


class MonthTests(ResumenCase):
    def test_month_by_month_newest_first_only_the_last_six(self):
        noon = timezone.localtime().replace(day=15, hour=12, minute=0, second=0, microsecond=0)

        def months_ago(count):
            year, month = divmod(noon.year * 12 + noon.month - 1 - count, 12)
            return noon.replace(year=year, month=month + 1)

        buy(ANA, "100.00", at=months_ago(0))
        buy(ANA, "50.50", at=months_ago(0), counter=True, status="confirmed")
        buy(ANA, "70.00", at=months_ago(2))
        buy(ANA, "70.00", at=months_ago(5))
        buy(ANA, "999.00", at=months_ago(6))
        buy(ANA, "999.00", at=months_ago(1), status="cancelled")
        give_back(buy(ANA, "999.00", at=months_ago(1)))
        buy(CARLA, "999.00", at=months_ago(1))

        answer = self.ask()["meses"]

        self.assertEqual(
            answer,
            [
                {"mes": f"{months_ago(0):%Y-%m}", "compras": 2, "total": "150.50"},
                {"mes": f"{months_ago(2):%Y-%m}", "compras": 1, "total": "70.00"},
                {"mes": f"{months_ago(5):%Y-%m}", "compras": 1, "total": "70.00"},
            ],
        )


class DoorTests(ResumenCase):
    def test_it_is_private_and_only_for_who_signed_in(self):
        self.assertEqual(self.ana.get(URL)["Cache-Control"], "private, no-store")
        self.assertEqual(APIClient().get(URL).status_code, 401)
        self.assertEqual(self.ana.post(URL, {}).status_code, 405)

    def test_the_queries_do_not_grow_with_the_purchases(self):
        buy(ANA, lines=[line(None, "Chorizo", pieces=1)])
        self.ask()  # the first request of a key writes the account in Django
        with CaptureQueriesContext(connection) as few:
            self.ask()
        for _ in range(5):
            buy(ANA, lines=[line(None, "Chorizo", pieces=1)])
            buy(ANA, counter=True, status="confirmed")

        with self.assertNumQueries(len(few)):
            self.ask()
