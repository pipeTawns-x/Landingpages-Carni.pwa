"""UI tests of "Hoy en la tienda", the orders board of the panel (/panel/pedidos/, orders:board).

Rule 1 of the owner: an order is born paid, so the board has four columns, Pagado, En
preparación, Listo and Entregado, and no pending one. Each card opens a modal (a native <dialog>
opened with invoker commands, no script) with the ticket, the delivery-code check and the refund
button. Rule 2: an order sold beyond the stock carries the "Segundo lote" mark. Rule 3: refunds
go only through Stripe: the refund button posts to orders:reembolsar with a required reason.
"""

import re
import uuid
from decimal import Decimal

from django.db import models
from django.urls import resolve, reverse
from django.utils import timezone

from ventas.models import PanelOrder
from ventas.tests.support import SalesTestCase


def make_order(status, name="Cliente", total="100.00", lines=None):
    now = timezone.now()
    row = PanelOrder(
        order_id=uuid.uuid4(),
        status=status,
        channel="web",
        customer_name=name,
        delivery_type="pickup",
        delivery_address={},
        currency="MXN",
        total_mxn=Decimal(total),
        created_at=now,
        updated_at=now,
        lines=lines or [],
    )
    # The mirror is read-only for Django: write it the way the database would.
    models.Model.save(row, force_insert=True)
    return row


def column_headings(html):
    return re.findall(r'<h2 id="col-[^"]+"[^>]*>\s*<span>([^<]+)</span>', html)


class BoardUiTests(SalesTestCase):
    def html(self):
        response = self.client.get(reverse("orders:board"))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_the_board_is_called_hoy_en_la_tienda(self):
        html = self.html()

        self.assertIn("<title>Hoy en la tienda · Panel", html)
        self.assertRegex(html, r"<h1[^>]*>\s*Hoy en la tienda\s*</h1>")

    def test_it_has_five_columns_from_paid_to_delivered_in_order(self):
        self.assertEqual(
            column_headings(self.html()),
            ["Pagado", "En preparación", "Listo", "En camino", "Entregado"],
        )

    def test_an_unpaid_or_cancelled_order_is_not_on_the_board(self):
        make_order("pending", name="Sin pagar")
        make_order("cancelled", name="Cancelada")
        make_order("confirmed", name="Pagada")

        html = self.html()

        self.assertNotIn("Sin pagar", html)
        self.assertNotIn("Cancelada", html)
        self.assertIn("Pagada", html)
        self.assertNotIn(">Pendiente<", html)

    def test_each_card_opens_a_modal_with_the_ticket(self):
        order = make_order(
            "confirmed",
            name="Lucía",
            total="250.00",
            lines=[
                {
                    "product_name": "Arrachera",
                    "quantity_kg": "1.000",
                    "pieces": None,
                    "unit_price": "250.00",
                    "subtotal": "250.00",
                }
            ],
        )

        html = self.html()

        dialog_id = f"pedido-{order.pk}"
        self.assertIn(f'commandfor="{dialog_id}" command="show-modal"', html)
        dialog = re.search(rf'<dialog id="{dialog_id}".*?</dialog>', html, flags=re.S)
        self.assertIsNotNone(dialog)
        ticket = dialog.group(0)
        self.assertIn("Arrachera", ticket)
        self.assertIn("$250.00", ticket)
        self.assertIn(order.short_id, ticket)
        self.assertIn('command="close"', ticket)

    def test_the_modal_calls_a_paid_order_pagado_never_confirmado(self):
        order = make_order("confirmed", name="Lucía")

        dialog = re.search(rf'<dialog id="pedido-{order.pk}".*?</dialog>', self.html(), flags=re.S)

        self.assertIn("Lucía · Pagado ·", dialog.group(0))
        self.assertNotIn("Confirmado", dialog.group(0))

    def test_the_modal_validates_the_delivery_code(self):
        order = make_order("ready", name="Lucía")

        dialog = re.search(rf'<dialog id="pedido-{order.pk}".*?</dialog>', self.html(), flags=re.S)

        self.assertIn("Código de entrega", dialog.group(0))
        self.assertRegex(dialog.group(0), r'<input[^>]*name="code"[^>]*inputmode="numeric"')

    def test_the_refund_posts_to_stripe_refunds_with_a_required_reason(self):
        order = make_order("confirmed", name="Lucía")

        dialog = re.search(rf'<dialog id="pedido-{order.pk}".*?</dialog>', self.html(), flags=re.S)
        form = re.search(r"<form[^>]*data-refund.*?</form>", dialog.group(0), flags=re.S).group(0)

        self.assertIn(f'action="{reverse("orders:reembolsar")}"', form)
        self.assertIn(f'name="order" value="{order.pk}"', form)
        self.assertRegex(form, r'<(input|textarea)[^>]*name="reason"[^>]*required')
        self.assertRegex(form, r"<button[^>]*>\s*Reembolsar con Stripe")
        self.assertNotRegex(form, r"<(button|fieldset)[^>]*\sdisabled[\s>]")
        self.assertIn("misma tarjeta", form)

    def test_a_card_offers_no_cancel_button_refunds_replace_it(self):
        make_order("confirmed")

        self.assertNotIn('name="status" value="cancelled"', self.html())

    def test_the_board_still_has_no_script_or_inline_style(self):
        make_order("confirmed")

        html = self.html()

        for forbidden in ("<script", "<style", " style=", " onclick=", "javascript:"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, html)


class SecondBatchMarkTests(SalesTestCase):
    """Rule 2: the board draws the "Segundo lote" mark from `order.second_batch`.

    The flag comes from `backend` (an order sold beyond the stock); the template is rendered with
    an order that carries it, so the mark is pinned before the mirror has the column.
    """

    def render(self, second_batch, shortfalls=()):
        from django.template.loader import render_to_string
        from django.test import RequestFactory

        from ventas.views.comun import with_labels

        order = with_labels(make_order("preparing", name="Lucía"))
        order.second_batch = second_batch
        order.shortfalls = list(shortfalls)
        request = RequestFactory().get(reverse("orders:board"))
        request.resolver_match = resolve(reverse("orders:board"))
        request.user = None
        columns = [{"status": "preparing", "label": "En preparación", "orders": [order]}]
        return render_to_string("ventas/tablero.html", {"columns": columns}, request=request)

    def test_an_order_sold_beyond_the_stock_carries_the_second_batch_mark(self):
        html = self.render(second_batch=True)

        self.assertIn(">Segundo lote</span>", html)
        self.assertIn("Segundo lote: se vendió sin stock; puede tardar más.", html)

    def test_an_order_within_the_stock_has_no_mark(self):
        # The labeled example below the board (data-example-lot) always says "Segundo lote";
        # only the live cards above it are read.
        self.assertNotIn("Segundo lote", self.render(second_batch=False).split("<details")[0])

    def test_the_modal_says_what_the_second_batch_is_short_of(self):
        html = self.render(
            second_batch=True,
            shortfalls=[{"product_id": 7, "product_name": "Arrachera", "short_qty": "0.750"}],
        )

        self.assertIn("Falta: 0.750 de Arrachera", html)


class StableSelectorTests(SalesTestCase):
    """Selectors the e2e of `publico` reads; they must not move when the classes change."""

    html = BoardUiTests.html

    def test_columns_cards_forms_and_modal_carry_stable_data_attributes(self):
        order = make_order("confirmed", name="Lucía")
        make_order("ready", name="Beto")  # The code form is drawn for a ready order only.

        html = self.html()

        self.assertIn('data-kanban-col="confirmed"', html)
        self.assertIn('data-kanban-col="delivered"', html)
        self.assertIn(f'data-order-card="{order.pk}"', html)
        self.assertIn('data-order-status="confirmed"', html)
        self.assertRegex(html, r'<form[^>]*data-advance[^>]*action="/panel/pedidos/[^"]+/mover/"')
        self.assertIn(f'data-ticket-modal="{order.pk}"', html)
        self.assertRegex(html, r"<form[^>]*data-code-form")
        self.assertRegex(html, r"<form[^>]*data-refund")

    def test_the_second_batch_card_carries_its_data_attribute(self):
        order = make_order("confirmed", name="Lucía")
        from django.db import connection

        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE panel_orders SET second_batch = 1 WHERE order_id = %s", [order.pk.hex]
            )

        self.assertIn("data-second-lot", self.html())


class DeliveryCodeFormTests(SalesTestCase):
    """The modal's code form posts to orders:validar_codigo; a pick-up order takes it when it is
    "ready", a delivery order when it is "out_for_delivery" (E9)."""

    html = BoardUiTests.html

    def dialog(self, order):
        return re.search(
            rf'<dialog id="pedido-{order.pk}".*?</dialog>', self.html(), flags=re.S
        ).group(0)

    def test_a_ready_order_posts_its_code_to_the_validation_endpoint(self):
        order = make_order("ready", name="Lucía")

        form = re.search(r"<form[^>]*data-code-form.*?</form>", self.dialog(order), flags=re.S)

        self.assertIn(f'action="{reverse("orders:validar_codigo")}"', form.group(0))
        self.assertIn(f'name="order" value="{order.pk}"', form.group(0))
        self.assertRegex(form.group(0), r'<input[^>]*name="code"[^>]*required')
        self.assertNotRegex(form.group(0), r"<(button|fieldset)[^>]*\sdisabled[\s>]")

    def test_the_code_field_takes_the_qr_text_a_scanner_types(self):
        order = make_order("ready", name="Lucía")

        field = re.search(r'<input[^>]*name="code"[^>]*>', self.dialog(order)).group(0)

        self.assertNotIn("pattern=", field)
        self.assertNotIn('maxlength="8"', field)

    def test_an_order_not_ready_says_when_the_code_is_checked(self):
        order = make_order("preparing", name="Lucía")

        dialog = self.dialog(order)

        self.assertNotIn("data-code-form", dialog)
        self.assertIn("El código se valida cuando el pedido está Listo para recoger.", dialog)


class CodeResultMessageTests(SalesTestCase):
    """A message tagged "code-result" by `backend` carries data-code-result for the e2e."""

    def render(self, tags):
        from django.template.loader import render_to_string

        return render_to_string("panel/messages.html", {"messages": [Msg(tags)]})

    def test_a_code_result_message_is_marked(self):
        self.assertRegex(self.render("code-result success"), r"<li[^>]*data-code-result")

    def test_other_messages_are_not(self):
        self.assertNotIn("data-code-result", self.render("success"))


class Msg:
    level_tag = "success"

    def __init__(self, tags):
        self.tags = tags

    def __str__(self):
        return "Código correcto: pedido entregado."


class CodeResultThroughTheViewTests(SalesTestCase):
    """End to end inside Django: a code check's message reaches the board marked for the e2e."""

    def test_the_message_of_a_code_check_carries_data_code_result(self):
        response = self.client.post(
            reverse("orders:validar_codigo"),
            {"order": str(uuid.uuid4()), "code": "123456"},
            follow=True,
        )

        html = response.content.decode()
        self.assertRegex(html, r"<li data-code-result[^>]*>")
