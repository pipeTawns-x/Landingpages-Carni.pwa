"""Tests of what the home of the panel says about the store: what is going on now and how it is
used.

Eduardo: the home is where everything that happens in the store is seen at once, with charts. These
tests pin the numbers of the new blocks (the open orders by stage, what needs a person today, when
people buy, who comes back and how they receive it) and that all of them count the same thing: a
sale is a paid order.
"""

import datetime
import json
import uuid
from decimal import Decimal
from unittest import mock

from django.db import DatabaseError, models
from django.template.loader import render_to_string
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from inventory.models import Product
from ventas import activity, domain, temporalidades
from ventas.models import OrderRefund, PanelOrder, PaymentAlert
from ventas.tests.support import SalesTestCase, make_store
from ventas.views import grafica

# A Tuesday, the 22nd of December 2026.
TODAY = datetime.date(2026, 12, 22)


def local(day, hour=12):
    return timezone.make_aware(datetime.datetime.combine(day, datetime.time(hour, 30)))


def sale(product, created, **fields):
    """Write a paid order of one kilo into the mirror the way the database would."""
    subtotal = fields.pop("subtotal", "100.00")
    row = PanelOrder(
        **{
            "order_id": uuid.uuid4(),
            "status": "delivered",
            "channel": "web",
            "customer_name": "Lucía Ramírez",
            "customer_phone": None,
            "delivery_type": "pickup",
            "currency": "MXN",
            "total_mxn": Decimal(subtotal),
            "created_at": created,
            "updated_at": created,
            "lines": [
                {
                    "product_id": product.pk,
                    "product_name": product.name,
                    "quantity_kg": "1.000",
                    "pieces": None,
                    "subtotal": subtotal,
                }
            ],
            **fields,
        }
    )
    models.Model.save(row, force_insert=True)
    return row


def refund(order, amount_minor, *, status="succeeded", currency="mxn", created=None):
    row = OrderRefund(
        id=OrderRefund.objects.count() + 1,
        order_id=order.pk,
        payment_id=1,
        amount_minor=amount_minor,
        currency=currency,
        reason="Faltó producto",
        requested_by="caja",
        status=status,
        created_at=created or order.created_at,
    )
    models.Model.save(row, force_insert=True)
    return row


class ActivityTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_store()
        cls.product = Product.objects.filter(price_unit="kg").first()

    def payload(self, days=7, today=TODAY):
        return grafica.sales_by_cut(today, days)


class PhoneKeyTests(SimpleTestCase):
    def test_the_same_phone_written_in_two_ways_is_one_customer(self):
        for written in ("+52 444 123 4567", "4441234567", "(444) 123-45-67", "52 1 444 123 4567"):
            with self.subTest(written=written):
                self.assertEqual(activity.phone_key(written), "4441234567")

    def test_what_is_not_a_whole_phone_identifies_nobody(self):
        for written in (None, "", "444", "sin teléfono"):
            with self.subTest(written=written):
                self.assertEqual(activity.phone_key(written), "")


class SaleTests(ActivityTestCase):
    def test_an_order_that_was_not_paid_is_not_a_sale_anywhere(self):
        sale(self.product, local(TODAY), status="confirmed")
        sale(self.product, local(TODAY), status="pending")
        sale(self.product, local(TODAY), status="cancelled")

        payload = self.payload()

        self.assertEqual(payload["totales"]["pedidos"], 1)
        self.assertEqual(payload["totales"]["ingresos_mxn"], "100.00")
        self.assertEqual(sum(cell["pedidos"] for cell in payload["horas"]), 1)

    def test_the_board_the_charts_and_the_home_share_one_list_of_what_a_sale_is(self):
        from ventas.views import tablero

        self.assertIs(tablero.BOARD_STATUSES, domain.SALE_STATUSES)
        self.assertEqual(domain.OPEN_STATUSES, domain.SALE_STATUSES[:-1])


class EightWeeksTests(ActivityTestCase):
    def test_eight_weeks_come_as_eight_bars_of_seven_whole_days(self):
        first = TODAY - datetime.timedelta(days=55)
        for day in (first, first + datetime.timedelta(days=6), first + datetime.timedelta(days=7)):
            sale(self.product, local(day))
        sale(self.product, local(TODAY), subtotal="250.00")

        with mock.patch("django.utils.timezone.localdate", return_value=TODAY):
            payload = grafica.sales_in(temporalidades.window("semana"))

        self.assertEqual(len(payload["serie"]), 8)
        self.assertEqual(
            [row["ingresos_mxn"] for row in payload["serie"]][:2], ["200.00", "100.00"]
        )
        self.assertEqual(payload["serie"][0]["fecha"], first)
        self.assertEqual(payload["serie"][-1]["ingresos_mxn"], "250.00")
        total = sum(Decimal(row["ingresos_mxn"]) for row in payload["serie"])
        self.assertEqual(str(total), payload["totales"]["ingresos_mxn"])

    def test_any_number_of_days_has_one_bar_per_day(self):
        for days in (1, 7, 30):
            with self.subTest(days=days):
                self.assertEqual(len(self.payload(days)["serie"]), days)


class HoursTests(ActivityTestCase):
    def test_each_order_counts_once_at_its_local_day_and_hour(self):
        sale(self.product, local(TODAY, 13))
        sale(self.product, local(TODAY, 13))
        sale(self.product, local(TODAY - datetime.timedelta(days=1), 9))

        self.assertEqual(
            self.payload()["horas"],
            [{"dia": 0, "hora": 9, "pedidos": 1}, {"dia": 1, "hora": 13, "pedidos": 2}],
        )


class CustomersTests(ActivityTestCase):
    def test_who_bought_before_the_period_comes_back_and_the_rest_are_new(self):
        sale(self.product, local(TODAY - datetime.timedelta(days=20)), customer_phone="4441234567")
        sale(self.product, local(TODAY), customer_phone="+52 444 123 4567")
        sale(self.product, local(TODAY), customer_phone="444 765 4321")
        sale(self.product, local(TODAY), customer_phone="4447654321")
        sale(self.product, local(TODAY), channel="mostrador")

        self.assertEqual(
            self.payload()["clientes"], {"nuevos": 1, "regresan": 1, "sin_telefono": 1}
        )

    def test_an_order_that_was_never_paid_does_not_make_a_customer(self):
        sale(
            self.product,
            local(TODAY - datetime.timedelta(days=20)),
            customer_phone="4441234567",
            status="cancelled",
        )
        sale(self.product, local(TODAY), customer_phone="4441234567")

        self.assertEqual(self.payload()["clientes"]["nuevos"], 1)

    def test_no_phone_and_no_name_leave_the_server(self):
        sale(self.product, local(TODAY), customer_phone="444 123 4567")

        body = json.dumps(self.payload(), default=str)

        self.assertNotIn("4567", body)
        self.assertNotIn("Lucía", body)


class WaysOutTests(ActivityTestCase):
    def test_a_counter_sale_is_not_told_apart_as_a_pick_up(self):
        sale(self.product, local(TODAY), channel="mostrador")
        sale(self.product, local(TODAY), delivery_type="delivery")
        sale(self.product, local(TODAY), delivery_type="delivery")
        sale(self.product, local(TODAY))

        self.assertEqual(
            self.payload()["entregas"],
            [
                {"tipo": "delivery", "nombre": "Envío a domicilio", "pedidos": 2},
                {"tipo": "mostrador", "nombre": "Mostrador", "pedidos": 1},
                {"tipo": "pickup", "nombre": "Recoger en tienda", "pedidos": 1},
            ],
        )


class AverageAndRefundTests(ActivityTestCase):
    def test_the_average_purchase_is_the_money_over_the_orders(self):
        sale(self.product, local(TODAY), subtotal="100.00")
        sale(self.product, local(TODAY), subtotal="150.05")

        self.assertEqual(self.payload()["compra_promedio_mxn"], "125.03")

    def test_without_sales_there_is_no_average(self):
        self.assertIsNone(self.payload()["compra_promedio_mxn"])

    def test_only_the_money_that_did_go_back_in_the_period_counts_as_refunded(self):
        order = sale(self.product, local(TODAY))
        refund(order, 4050)
        refund(order, 1000, status="failed")
        refund(order, 2000, status="requested")
        refund(order, 9900, created=local(TODAY - datetime.timedelta(days=8)))

        self.assertEqual(self.payload()["reembolsos"], {"cuantos": 1, "importe_mxn": "40.50"})

    def test_a_refund_in_dollars_is_told_in_pesos_at_the_rate_of_its_order(self):
        order = sale(self.product, local(TODAY), fx_rate_used=Decimal("18.5000"))
        refund(order, 1000, currency="usd")

        self.assertEqual(self.payload()["reembolsos"]["importe_mxn"], "185.00")

    def test_the_queries_do_not_grow_with_the_orders(self):
        for number in range(6):
            sale(self.product, local(TODAY), customer_phone=f"44400000{number:02d}")

        # The orders, their products, who had bought before and the refunds.
        with self.assertNumQueries(4):
            self.payload()


class StoreNowTests(SalesTestCase):
    """The first row of the home: today's sales, the open orders and what needs a person."""

    def setUp(self):
        super().setUp()
        self.product = Product.objects.filter(price_unit="kg").first()
        self.now = timezone.now()
        # Late counts open hours only: an order of yesterday is still on time on a Sunday.
        self.a_week_ago = self.now - datetime.timedelta(days=7)

    def home(self):
        response = self.client.get(reverse("panel:inicio"))
        self.assertEqual(response.status_code, 200)
        return response

    def test_the_open_orders_are_counted_by_stage_and_the_late_ones_apart(self):
        for status in ("confirmed", "confirmed", "ready", "out_for_delivery"):
            sale(self.product, self.now, status=status)
        sale(self.product, self.a_week_ago, status="preparing")
        sale(self.product, self.now, status="delivered")
        sale(self.product, self.now, status="pending")

        ahora = self.home().context["ahora"]

        self.assertEqual(
            [(stage["label"], stage["count"]) for stage in ahora["stages"]],
            [("Pagado", 2), ("En preparación", 1), ("Listo", 1), ("En camino", 1)],
        )
        self.assertEqual((ahora["open"], ahora["late"]), (5, 1))
        self.assertEqual([stage["step"] for stage in ahora["stages"]], [10, 5, 5, 5])

    def test_a_failed_refund_stops_calling_once_its_amount_was_asked_again(self):
        order = sale(self.product, self.now, status="cancelled")
        refund(order, 1000, status="failed")
        refund(order, 999)
        self.assertContains(self.home(), "1 reembolso no salió")

        refund(order, 1000)

        self.assertNotContains(self.home(), "reembolso no salió")

    def test_what_needs_a_person_today_is_said_with_words_and_a_way_to_solve_it(self):
        sale(self.product, self.a_week_ago, status="preparing")
        owed = sale(
            self.product,
            self.now,
            status="confirmed",
            shortfalls=[{"product_id": self.product.pk, "short_qty": "0.750"}],
        )
        refund(owed, 1000, status="failed")

        response = self.home()

        self.assertContains(response, "1 pedido atrasado")
        self.assertContains(response, "1 pedido espera un segundo lote")
        self.assertContains(response, "1 reembolso no salió")
        self.assertEqual(
            [entry["key"] for entry in response.context["ahora"]["attention"]][:3],
            ["late", "refunds", "owed"],
        )
        self.assertContains(response, f'href="{reverse("ventas:pedido_detalle", args=[owed.pk])}"')
        self.assertNotContains(response, "Todo en orden")

    def test_a_quiet_store_says_so(self):
        Product.objects.update(stock=Decimal("50"))

        response = self.home()

        self.assertEqual(response.context["ahora"]["attention"], [])
        self.assertContains(response, "Todo en orden")

    def test_charges_that_could_not_be_read_are_not_taken_for_none(self):
        with mock.patch.object(PaymentAlert, "objects") as alerts:
            alerts.all.side_effect = DatabaseError
            response = self.home()

        self.assertContains(response, "No pude revisar los cobros sin pedido")
        self.assertNotContains(response, "Todo en orden")

    def test_the_card_of_today_is_the_last_bar_of_the_board(self):
        # A delivery fee is in the total of the order and not in its cuts: the card has to take
        # the same number as the board, or the home says two different things about today.
        sale(self.product, self.now, subtotal="300.00", total_mxn=Decimal("345.00"))
        yesterday = self.now - datetime.timedelta(days=1)
        sale(self.product, yesterday, subtotal="120.00")
        sale(self.product, self.now - datetime.timedelta(days=7), subtotal="80.00")

        hoy = self.home().context["hoy"]
        board = grafica.sales_by_cut(timezone.localdate(), 7)

        self.assertEqual(hoy["total"], board["serie"][-1]["ingresos_mxn"])
        self.assertEqual((hoy["total"], hoy["pedidos"]), ("300.00", 1))
        self.assertEqual((hoy["ayer"], hoy["semana_pasada"]), ("120.00", "80.00"))


class UnconfirmedSaleTests(SalesTestCase):
    def test_a_counter_sale_nobody_confirmed_is_told_because_no_total_counts_it(self):
        now = timezone.now()
        sale(self.store["bistec"], now, status="pending", channel="mostrador")
        before = now - datetime.timedelta(hours=2)
        oldest = sale(self.store["bistec"], before, status="pending", channel="mostrador")

        context = self.client.get(reverse("panel:inicio")).context
        [entry] = [row for row in context["ahora"]["attention"] if row["key"] == "unconfirmed"]

        self.assertEqual(entry["text"], "2 ventas sin confirmar")
        self.assertEqual(entry["detail"], "No suman hasta que confirmes el pago")
        self.assertEqual(entry["href"], reverse("ventas:pedido_detalle", args=[oldest.pk]))
        self.assertEqual((context["hoy"]["total"], context["ahora"]["open"]), ("0.00", 0))


class AttentionIconTests(SimpleTestCase):
    def test_each_notice_has_its_own_icon_and_what_is_urgent_the_warning(self):
        def icon(key, urgent=False):
            return render_to_string("ventas/_attention_icon.html", {"key": key, "urgent": urgent})

        calm = [icon(key) for key in ("unconfirmed", "owed", "shelves", "refunding", "rate")]

        self.assertEqual(len(set(calm)), len(calm))
        self.assertEqual(icon("late", urgent=True), icon("charges", urgent=True))
        self.assertNotIn(icon("late", urgent=True), calm)


class RunningOutTests(SalesTestCase):
    def test_what_sells_the_most_comes_first_and_what_nobody_buys_is_not_an_alarm(self):
        often, seldom = self.store["molida"], self.store["bistec"]
        never = Product.objects.create(
            category=often.category, name="Aguja Norteña", price_per_kg=Decimal("180.00")
        )
        Product.objects.update(stock=0)
        for _ in range(3):
            sale(often, timezone.now())
        sale(seldom, timezone.now())

        response = self.client.get(reverse("panel:inicio"))
        shelves = response.context["estantes"]

        names = [row["name"] for row in shelves["selling"]]
        self.assertEqual(names[:2], [often.name, seldom.name])
        self.assertNotIn(never.name, names)
        self.assertGreaterEqual(shelves["resting"], 1)
        self.assertEqual(shelves["selling"][0]["sold"], "3 kg")
        self.assertContains(response, 'id="se-acaba"')
        # With no photo, its first letter keeps the names in one column.
        self.assertRegex(
            response.content.decode(), rf"place-items-center[^>]*>{often.name[0]}</span>"
        )
        attention = response.context["ahora"]["attention"]
        [entry] = [row for row in attention if row["key"] == "shelves"]
        self.assertEqual(entry["text"], "2 cortes que vendes se acaban")

    def test_the_bar_says_how_many_products_have_enough_little_and_nothing(self):
        for key, stock in (("bistec", "50"), ("molida", "3"), ("camiseta", "0")):
            Product.objects.filter(pk=self.store[key].pk).update(stock=Decimal(stock))

        response = self.client.get(reverse("panel:inicio"))
        levels = response.context["estantes"]["levels"]

        self.assertEqual(
            [(level["label"], level["count"]) for level in levels],
            [("Con suficiente", 1), ("Con poco (5 o menos)", 1), ("Agotados", 1)],
        )
        # The three parts fill the bar without touching or going out of it.
        for before, after in zip(levels, levels[1:], strict=False):
            self.assertGreater(after["x"], before["x"] + before["width"])
        self.assertAlmostEqual(levels[-1]["x"] + levels[-1]["width"], 1000, delta=2)

    def test_a_level_with_no_product_takes_no_place_in_the_bar(self):
        Product.objects.update(stock=Decimal("50"))

        levels = self.client.get(reverse("panel:inicio")).context["estantes"]["levels"]

        self.assertEqual([level["width"] for level in levels], [1000, 0, 0])
