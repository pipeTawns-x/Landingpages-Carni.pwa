"""`GET /api/v1/cuenta/compras/<uuid>/`: the lines of a purchase.

Those of a counter sale come from its ticket.
"""

import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from api.tests.test_cuenta import make_account, with_key
from api.tests.test_resumen import buy, line
from cart.models import Cart, CartItem, SaleMode
from order_manager.models import Order
from ventas.tests.support import make_store

ANA = uuid.UUID("00000000-0000-4000-8000-00000000a001")


def url(order_id):
    return f"/api/v1/cuenta/compras/{order_id}/"


class LinesCase(TestCase):
    def setUp(self):
        make_account(ANA, "Ana Ruiz")
        self.ana = with_key(ANA)
        self.store = make_store()
        self.steak = self.store["bistec"]
        self.mince = self.store["molida"]
        self.cashier = get_user_model().objects.create(username="caja")

    def ticket(self, order_id, *items):
        cart = Cart.objects.create(user=self.cashier)
        for product, quantity, mode in items:
            CartItem.objects.create(
                cart=cart, product_id=product.pk, quantity=Decimal(quantity), sale_mode=mode
            )
        Order.objects.create(cart=cart, total=Decimal("100.00"), supabase_order_id=order_id)

    def lines(self, order_id):
        response = self.ana.get(url(order_id))
        self.assertEqual(response.status_code, 200)
        return response.json()["renglones"]


class OnlineLinesTests(LinesCase):
    def test_each_line_says_what_how_much_and_what_it_cost(self):
        order = buy(
            ANA,
            lines=[
                line(self.steak.pk, "Bistec", kilos="1.500", subtotal="300.00"),
                line(None, "Chorizo", pieces=2, subtotal="80.5"),
            ],
        )

        self.assertEqual(
            self.lines(order),
            [
                {
                    "producto": self.steak.pk,
                    "nombre": "Bistec",
                    "cantidad": "1.5",
                    "unidad": "kg",
                    "importe": "300.00",
                    "url": f"/productos/{self.steak.pk}/",
                },
                {
                    "producto": None,
                    "nombre": "Chorizo",
                    "cantidad": "2",
                    "unidad": "piezas",
                    "importe": "80.50",
                    "url": "",
                },
            ],
        )


class CounterLinesTests(LinesCase):
    def test_they_come_from_the_ticket_with_the_money_the_store_charged(self):
        order = buy(
            ANA,
            counter=True,
            status="confirmed",
            lines=[line(self.steak.pk, "as it was sold", kilos="2.000", subtotal="400.00")],
        )
        self.ticket(order, (self.steak, "2", SaleMode.WEIGHT))

        self.assertEqual(
            self.lines(order),
            [
                {
                    "producto": self.steak.pk,
                    "nombre": "Bistec",
                    "cantidad": "2",
                    "unidad": "kg",
                    "importe": "400.00",
                    "url": f"/productos/{self.steak.pk}/",
                }
            ],
        )

    def test_a_sale_without_a_ticket_still_shows_its_lines(self):
        order = buy(ANA, counter=True, status="confirmed", lines=[line(None, "Chorizo", pieces=1)])

        self.assertEqual([row["nombre"] for row in self.lines(order)], ["Chorizo"])

    def test_more_lines_do_not_make_more_queries(self):
        products = [self.steak, self.mince, self.store["camiseta"]]
        counts = []
        for size in (1, 3):
            sold = [line(p.pk, p.name, subtotal="10.00") for p in products[:size]]
            order = buy(ANA, counter=True, status="confirmed", lines=sold)
            self.ticket(order, *[(p, "1", SaleMode.WEIGHT) for p in products[:size]])
            self.lines(order)  # the first request of a key writes the account in Django
            with CaptureQueriesContext(connection) as seen:
                self.assertEqual(len(self.lines(order)), size)
            counts.append(len(seen))

        self.assertEqual(counts[0], counts[1])
