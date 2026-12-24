"""The page of one order (ventas:pedido_detalle): whose it is, when it was promised, its money."""

import datetime

from django.db import models
from django.urls import reverse
from django.utils import timezone

from ventas.tests.support import SalesTestCase, never_closes
from ventas.tests.test_dashboard import make_order
from ventas.tests.test_ticket_modal import paid_order


class OrderPageTests(SalesTestCase):
    def setUp(self):
        super().setUp()
        never_closes(self)

    def page(self, order):
        response = self.client.get(reverse("ventas:pedido_detalle", args=[order.pk]))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_the_title_is_the_customer_and_the_code_stays_on_the_page(self):
        order = make_order("confirmed", name="Lupita Hernández")

        html = self.page(order)

        self.assertRegex(html, r"<h1[^>]*>\s*Lupita Hernández\s*</h1>")
        self.assertIn("<title>Pedido de Lupita Hernández ·", html)
        self.assertIn(f"#{str(order.pk)[:8]}", html)

    def test_an_order_with_no_name_is_titled_by_its_code(self):
        order = make_order("confirmed", name="")

        self.assertRegex(self.page(order), rf"<h1[^>]*>\s*Pedido #?{str(order.pk)[:8]}\s*</h1>")

    def test_an_open_order_says_when_it_was_promised(self):
        paid = timezone.now() - datetime.timedelta(minutes=5)
        order = make_order("preparing", created_at=paid)
        promised = timezone.localtime(paid + datetime.timedelta(hours=4))

        html = self.page(order)

        self.assertIn(f"{promised:%d/%m/%Y, %H:%M}", html)
        self.assertNotIn("Atrasado", html)

    def test_an_order_past_its_hour_is_marked(self):
        order = make_order("ready", created_at=timezone.now() - datetime.timedelta(hours=6))

        self.assertIn("Atrasado", self.page(order))

    def test_cancelling_asks_first_and_says_what_it_does(self):
        for status, words in (
            ("pending", "No se puede deshacer."),
            ("preparing", "Sus productos vuelven al inventario y no se puede deshacer."),
        ):
            with self.subTest(status=status):
                html = self.page(make_order(status))

                fold = html.partition('<details class="pregunta"')[2].partition("</details>")[0]
                self.assertIn(words, fold)
                self.assertIn("Sí, cancelar", fold)
                # No other button of the page cancels.
                self.assertEqual(
                    (html.count('value="cancelled"'), fold.count('value="cancelled"')), (1, 1)
                )

    def test_an_order_that_is_over_promises_nothing(self):
        for status in ("pending", "delivered", "cancelled"):
            with self.subTest(status=status):
                order = make_order(status, created_at=timezone.now() - datetime.timedelta(hours=6))

                html = self.page(order)

                self.assertNotIn("Para el", html)
                self.assertNotIn("Atrasado", html)

    def test_the_money_of_each_line_separates_its_thousands(self):
        order = paid_order()
        order.lines = [{**order.lines[0], "subtotal": "2450.00", "unit_price": "1225.00"}]
        models.Model.save(order, update_fields=["lines"])

        html = self.page(order)

        self.assertIn("$2,450.00", html)
        self.assertIn("$1,225.00", html)
