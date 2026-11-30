"""UI tests of the richer cards of "Hoy en la tienda" (Eduardo, round 2: verdara-dashboard level).

Each card says what to prepare at a glance: how many products and which ones, the channel, how
the order leaves the store, how long ago it was paid (orders are born paid, so `created_at` is the
moment of payment), and a late mark when `backend` flags it. Above the columns, a summary strip
counts each column.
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


def card_of(html, order):
    """The card of `order` up to its modal (the card holds lists of its own)."""
    match = re.search(rf'<li data-order-card="{order.pk}".*?(?=<dialog)', html, flags=re.S)
    return match.group(0) if match else ""


class RichCardTests(SalesTestCase):
    html = board.BoardUiTests.html

    def test_a_card_counts_its_products_and_names_the_first_two(self):
        order = make_order("confirmed", name="Lucía", lines=LINES)

        card = card_of(self.html(), order)

        self.assertIn("3 productos", card)
        self.assertIn("Arrachera, Chorizo y 1 más", card)

    def test_a_card_says_how_the_order_leaves_and_its_channel(self):
        order = make_order("confirmed", name="Lucía", lines=LINES)

        card = card_of(self.html(), order)

        self.assertIn("Recoger en tienda", card)
        self.assertIn("Tienda en línea", card)

    def test_a_card_says_how_long_ago_it_was_paid(self):
        order = make_order("confirmed", name="Lucía", lines=LINES)

        card = card_of(self.html(), order)

        self.assertRegex(card, r"Pagado hace\s+0\xa0minutos|Pagado hace\s+0 minutos")
        self.assertRegex(card, r'<time datetime="\d{4}-\d{2}-\d{2}T')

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

    def render(self, is_late, late_after_minutes=30):
        order = with_labels(make_order("preparing", name="Lucía", lines=LINES))
        order.is_late = is_late
        request = RequestFactory().get(reverse("orders:board"))
        request.resolver_match = resolve(reverse("orders:board"))
        request.user = None
        columns = [{"status": "preparing", "label": "En preparación", "orders": [order]}]
        return render_to_string(
            "ventas/tablero.html",
            {"columns": columns, "late_after_minutes": late_after_minutes},
            request=request,
        )

    def test_a_late_order_carries_the_late_mark_and_its_threshold(self):
        html = self.render(is_late=True)

        self.assertIn("data-late", html)
        self.assertIn(">Atrasado</span>", html)
        self.assertIn("más de 30 min", html)

    def test_a_window_of_whole_hours_reads_in_hours(self):
        self.assertIn("más de 4 h", self.render(is_late=True, late_after_minutes=240))

    def test_an_order_on_time_has_no_late_mark(self):
        self.assertNotIn("Atrasado", self.render(is_late=False))


class ElapsedTimeTests(SalesTestCase):
    html = board.BoardUiTests.html

    def test_an_order_paid_two_hours_ago_says_so(self):
        order = make_order("confirmed", name="Lucía", lines=LINES)
        two_hours_ago = timezone.now() - datetime.timedelta(hours=2)
        from django.db import connection

        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE panel_orders SET created_at = %s WHERE order_id = %s",
                [two_hours_ago, order.pk.hex],
            )

        self.assertRegex(
            card_of(self.html(), order), r"Pagado hace\s+2\xa0horas|Pagado hace 2 horas"
        )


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

    def test_five_hours_and_some_minutes_read_as_five_hours_on_the_card(self):
        order = self.paid_ago(datetime.timedelta(hours=5, minutes=46))

        card = re.sub(r"\s+", " ", card_of(self.html(), order).replace("\xa0", " "))

        self.assertIn("Pagado hace 5 horas", card)
        self.assertNotIn("minutos", card)

    def test_a_day_and_some_hours_read_as_one_day_in_the_modal(self):
        order = self.paid_ago(datetime.timedelta(days=1, hours=5))

        html = self.html().replace("\xa0", " ")
        dialog = re.search(rf'<dialog id="pedido-{order.pk}".*?</dialog>', html, flags=re.S)

        self.assertIn("Pagado hace 1 día", dialog.group(0))
        self.assertNotIn("horas", dialog.group(0))
