"""UI tests of the richer cards of "Pedidos" (Eduardo, round 2: verdara-dashboard level).

Each card says what to prepare at a glance: how many products and which ones, the channel, how
the order leaves the store, how long ago it was paid (orders are born paid, so `created_at` is the
moment of payment), and a late mark when `backend` flags it. Above the columns, a summary strip
says how many orders are open, how many are late, how many came in today and the average time; the
count of each stage is in the head of its column.
"""

import datetime
import re

from django.template.loader import render_to_string
from django.test import RequestFactory
from django.urls import resolve, reverse
from django.utils import timezone

from panel import test_ui_tablero as board
from panel.test_ui_tablero import make_order
from ventas.tests.support import SalesTestCase
from ventas.views.comun import with_labels

LINES = [
    {
        "product_name": "Arrachera",
        "quantity_kg": "1.000",
        "pieces": None,
        "unit_price": "449.00",
        "subtotal": "449.00",
    },
    {
        "product_name": "Chorizo",
        "quantity_kg": "0.500",
        "pieces": None,
        "unit_price": "180.00",
        "subtotal": "90.00",
    },
    {
        "product_name": "Pollo entero",
        "quantity_kg": "0.000",
        "pieces": 2,
        "unit_price": "120.00",
        "subtotal": "240.00",
    },
]


class RichCardTests(SalesTestCase):
    html = board.BoardUiTests.html

    def test_the_columns_carry_their_own_counts(self):
        # Round 4: the strip above the board is a summary (open, late, today, average time); the
        # count of each stage is the chip in the header of its column.
        make_order("confirmed", lines=LINES)
        make_order("confirmed", lines=LINES)
        make_order("ready", lines=LINES)

        html = self.html()
        counts = {
            status: int(count)
            for status, count in re.findall(
                r'data-kanban-col="(\w+)".*?tabular-nums">(\d+)</span>', html, flags=re.S
            )
        }

        self.assertEqual(
            counts,
            {"confirmed": 2, "preparing": 0, "ready": 1, "out_for_delivery": 0, "delivered": 0},
        )


class LateMarkTests(SalesTestCase):
    """`is_late` comes from `backend`; the template is rendered with it to pin the mark."""

    def render(self, is_late):
        order = with_labels(make_order("preparing", name="Lucía", lines=LINES))
        order.is_late = is_late
        request = RequestFactory().get(reverse("orders:board"))
        request.resolver_match = resolve(reverse("orders:board"))
        request.user = None
        columns = [{"status": "preparing", "label": "En preparación", "orders": [order]}]
        return render_to_string(
            "ventas/tablero.html",
            {"columns": columns, "late_after_hours": 4},
            request=request,
        )

    def test_a_late_order_carries_the_late_mark_and_the_help_says_the_rule(self):
        html = self.render(is_late=True)

        self.assertIn("data-late", html)
        self.assertIn(">Atrasado</span>", html)
        self.assertIn("pasa de 4 h sin entregarse", html)
        self.assertIn("Solo cuentan las horas en que la tienda está abierta", html)

    def test_an_order_on_time_has_no_late_mark(self):
        self.assertNotIn("Atrasado", self.render(is_late=False))


class LargestUnitTests(SalesTestCase):
    """Eduardo, junta: the elapsed time reads in its largest unit ("hace 5 horas"), on the card
    and in the ticket modal."""

    html = board.BoardUiTests.html

    def paid_ago(self, delta):
        order = make_order("confirmed", name="Lucía", lines=LINES)
        from django.db import connection

        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE panel_orders SET created_at = %s WHERE order_id = %s",
                [timezone.now() - delta, order.pk.hex],
            )
        return order

    def test_a_day_and_some_hours_read_as_one_day_in_the_modal(self):
        order = self.paid_ago(datetime.timedelta(days=1, hours=5))

        html = self.html().replace("\xa0", " ")
        dialog = re.search(rf'<dialog id="pedido-{order.pk}".*?</dialog>', html, flags=re.S)

        self.assertIn("Pagado hace 1 día", dialog.group(0))
        self.assertNotIn("horas", dialog.group(0))
