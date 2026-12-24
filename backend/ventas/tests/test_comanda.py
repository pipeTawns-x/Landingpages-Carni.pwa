"""Tests of the comanda: the printable sheet of an order that the cutting table works from.

The sheet uses the template tools a print page needs: it extends a print base, loops over the
lines of the order and includes one row per line with the variables `renglon`, `numero` and
`sombreada`, and it formats with filters (`date`, `default`, `floatformat`, `pluralize` and the
store's own `kg`). What the staff or a customer typed is drawn as text, and the page keeps to the
CSP of the panel: its own stylesheet and script, nothing inline.

The seams under test are the public ones: the `kg` filter (called as a pure function and loaded
by name in a template), the page over HTTP (`orders:comanda`) and the static files as the finders
serve them. Nothing here reaches into a private helper.
"""

import re
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.db import models
from django.template import Context, Template
from django.test import SimpleTestCase
from django.urls import resolve, reverse
from django.utils import timezone

from panel.tests import hand_off, insert_profile
from ventas.models import PanelOrder
from ventas.templatetags.medidas import kg
from ventas.tests.support import SalesTestCase

STORE = "Carnicería El Señor de La Misericordia"


def line(name, kilos, mode="weight", pieces=None, note=None):
    """One line of `PanelOrder.lines`, as the `panel_orders` view writes it (numbers as text)."""
    return {
        "product_id": 1,
        "product_name": name,
        "sale_mode": mode,
        "quantity_kg": kilos,
        "pieces": pieces,
        "unit_price": "180.00",
        "discount": "0.00",
        "subtotal": "0.00",
        "note": note,
    }


# Ana's order: half a kilo of steak, a kilo and a quarter of ground beef, three pork chops and one
# whole chicken. Four lines, so two of them are the shaded ones.
ANA_LINES = [
    line("Bistec", "0.500"),
    line("Molida de res", "1.250", note="Molida dos veces"),
    line("Chuleta de cerdo", "0.900", mode="pieces", pieces=3),
    line("Pollo entero", "0.000", mode="pieces", pieces=1),
]


def make_order(lines=(), notes=None, created_at=None, **fields):
    """Write an order to the mirror the way the database would (Django never does)."""
    now = timezone.now()
    row = PanelOrder(
        order_id=uuid.uuid4(),
        status=fields.get("status", "confirmed"),
        channel="mostrador",
        customer_name=fields.get("customer_name", "Ana Pérez"),
        customer_phone=fields.get("customer_phone", "444 123 4567"),
        delivery_type=fields.get("delivery_type", "pickup"),
        delivery_address=fields.get("delivery_address", {}),
        notes=notes,
        payment_method="efectivo",
        currency=fields.get("currency", "MXN"),
        total_mxn=fields.get("total_mxn", Decimal("90.70")),
        total_usd=fields.get("total_usd"),
        created_at=created_at or now,
        updated_at=now,
        lines=list(lines),
    )
    # The mirror is read-only for Django: write it the way the database would.
    models.Model.save(row, force_insert=True)
    return row


def text_of(markup):
    """The text of a piece of HTML: tags dropped, white space collapsed."""
    return " ".join(re.sub(r"<[^>]+>", " ", markup).split())


def rows_of(html):
    """The rows of the lines as (css classes, text of each cell), in page order."""
    rows = []
    for classes, body in re.findall(r'<tr class="(renglon[^"]*)">(.*?)</tr>', html, re.DOTALL):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", body, re.DOTALL)
        rows.append((classes.split(), [text_of(cell) for cell in cells]))
    return rows


def directives(header):
    """The CSP as {directive: [sources]}."""
    parsed = {}
    for part in header.split(";"):
        words = part.split()
        if words:
            parsed[words[0]] = words[1:]
    return parsed


def static_text(path):
    """The text of a static file, found the way `collectstatic` finds it."""
    found = finders.find(path)
    if found is None:
        raise AssertionError(f"{path} is not served by the static finders")
    return Path(found).read_text(encoding="utf-8")


def luminance(hex_color):
    """Relative luminance of a `rrggbb` color (WCAG 2.x)."""
    channels = []
    for start in (0, 2, 4):
        value = int(hex_color[start : start + 2], 16) / 255
        channels.append(value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


class KgFilterTests(SimpleTestCase):
    """`|kg` is a pure function of its value: no database, no settings."""

    def test_less_than_a_kilo_is_written_in_grams(self):
        for value in (0.5, Decimal("0.5"), "0.5", "0.500", " 0.5 "):
            with self.subTest(value=value):
                self.assertEqual(kg(value), "500 g")

    def test_a_kilo_or_more_is_written_in_kilos_with_three_decimals(self):
        cases = [
            (Decimal("1.25"), "1.250 kg"),
            (1.25, "1.250 kg"),
            ("1.25", "1.250 kg"),
            (1, "1.000 kg"),
            ("12.5", "12.500 kg"),
        ]
        for value, text in cases:
            with self.subTest(value=value):
                self.assertEqual(kg(value), text)

    def test_the_gram_is_the_unit_of_the_cut_and_the_kilo_starts_at_one_thousand_of_them(self):
        cases = [
            ("0", "0 g"),
            ("0.001", "1 g"),
            ("0.4536", "454 g"),
            ("0.999", "999 g"),
            ("1", "1.000 kg"),
            # Rounded to the gram first, so it never reads "1000 g".
            ("0.9996", "1.000 kg"),
        ]
        for value, text in cases:
            with self.subTest(value=value):
                self.assertEqual(kg(value), text)

    def test_a_missing_or_invalid_value_is_an_empty_string(self):
        invalid = [
            None,
            "",
            "   ",
            "abc",
            "1,5",
            Decimal("NaN"),
            float("inf"),
            True,
            [],
            {},
            -0.5,
            "-1",
            # Too many digits to round to the gram: not a weight of any cut.
            "1e30",
        ]
        for value in invalid:
            with self.subTest(value=value):
                self.assertEqual(kg(value), "")

    def test_the_library_is_loaded_by_name_in_a_template(self):
        html = Template("{% load medidas %}{{ amount|kg }}").render(Context({"amount": "0.454"}))

        self.assertEqual(html, "454 g")


class ComandaTestCase(SalesTestCase):
    """A panel admin signed in (SalesTestCase), and Ana's order in the mirror."""

    def setUp(self):
        super().setUp()
        self.order = make_order(ANA_LINES, notes="Sin grasa, por favor")

    def url_of(self, order):
        return reverse("orders:comanda", args=[order.pk])

    def page_of(self, order):
        response = self.client.get(self.url_of(order))
        self.assertEqual(response.status_code, 200)
        return response


class ComandaPageTests(ComandaTestCase):
    def test_the_url_is_the_one_of_the_contract(self):
        self.assertEqual(self.url_of(self.order), f"/panel/pedidos/{self.order.pk}/comanda/")

    def test_the_sheet_extends_the_print_base_and_includes_one_row_per_line(self):
        response = self.page_of(self.order)

        self.assertTemplateUsed(response, "ventas/comanda/comanda.html")
        self.assertTemplateUsed(response, "ventas/comanda/base_impresion.html")
        self.assertTemplateUsed(response, "ventas/comanda/_renglon.html", count=len(ANA_LINES))
        # A sheet for the table, not a page of the panel: no menu, no tab bar.
        self.assertTemplateNotUsed(response, "panel/base.html")

    def test_the_lines_come_in_the_order_of_the_order_and_are_numbered(self):
        rows = rows_of(self.page_of(self.order).content.decode())

        self.assertEqual(
            [(cells[0], cells[1]) for _, cells in rows],
            [(str(n), item["product_name"]) for n, item in enumerate(ANA_LINES, start=1)],
        )

    def test_every_second_row_is_marked_shaded(self):
        rows = rows_of(self.page_of(self.order).content.decode())

        self.assertEqual(
            ["renglon--sombreada" in classes for classes, _ in rows],
            [False, True, False, True],
        )

    def test_the_shading_keeps_alternating_down_a_longer_order(self):
        six = make_order([line(f"Corte {n}", "1.000") for n in range(1, 7)])

        rows = rows_of(self.page_of(six).content.decode())

        self.assertEqual(
            [n for n, (classes, _) in enumerate(rows, start=1) if "renglon--sombreada" in classes],
            [2, 4, 6],
        )

    def test_kilo_lines_show_the_quantity_with_the_kg_filter_and_piece_lines_show_pieces(self):
        rows = rows_of(self.page_of(self.order).content.decode())

        self.assertEqual(
            [cells[2] for _, cells in rows], ["500 g", "1.250 kg", "3 piezas", "1 pieza"]
        )

    def test_a_line_shows_its_preparation_note_or_a_dash(self):
        rows = rows_of(self.page_of(self.order).content.decode())

        self.assertEqual([cells[3] for _, cells in rows], ["—", "Molida dos veces", "—", "—"])

    def test_a_money_line_shows_the_kilos_the_store_worked_out(self):
        order = make_order([line("Arrachera", "0.454", mode="money")])

        rows = rows_of(self.page_of(order).content.decode())

        self.assertEqual(rows[0][1][2], "454 g")

    def test_an_order_without_lines_says_so_instead_of_an_empty_table(self):
        order = make_order([])

        response = self.page_of(order)

        self.assertEqual(rows_of(response.content.decode()), [])
        self.assertContains(response, "Este pedido no tiene productos.")

    def test_the_header_carries_the_folio_the_delivery_and_the_customer(self):
        order = make_order(ANA_LINES, delivery_type="delivery")

        response = self.page_of(order)

        self.assertContains(response, f"<title>Comanda {order.short_id} · {STORE}</title>")
        self.assertContains(response, order.short_id)
        self.assertContains(response, "Envío a domicilio")
        self.assertContains(response, "Ana Pérez")

    def test_a_cancelled_order_says_it_must_not_be_prepared(self):
        order = make_order(ANA_LINES, status="cancelled")

        self.assertContains(self.page_of(order), "Pedido cancelado: no preparar")

    def test_an_order_that_is_not_cancelled_carries_no_cancellation_notice(self):
        self.assertNotContains(self.page_of(self.order), "Pedido cancelado")

    def test_a_pickup_order_says_it_is_picked_up_in_the_store(self):
        self.assertContains(self.page_of(self.order), "Recoger en tienda")

    def test_the_date_is_shown_in_local_time(self):
        # 02:30 UTC on the 15th is 20:30 on the 14th in Mexico City (UTC-6, no daylight saving).
        order = make_order(ANA_LINES, created_at=datetime(2026, 12, 15, 2, 30, tzinfo=UTC))

        self.assertContains(self.page_of(order), "14/12/2026 20:30")

    def test_the_notes_default_to_sin_notas(self):
        order = make_order(ANA_LINES, notes=None)

        self.assertContains(self.page_of(order), "Sin notas")

    def test_the_notes_of_the_order_show_when_there_are_some(self):
        response = self.page_of(self.order)

        self.assertContains(response, "Sin grasa, por favor")
        self.assertNotContains(response, "Sin notas")

    def test_the_totals_have_two_decimals(self):
        order = make_order(
            ANA_LINES, currency="USD", total_mxn=Decimal("1250"), total_usd=Decimal("62.5")
        )

        response = self.page_of(order)

        self.assertContains(response, "$1,250.00 MXN")
        self.assertContains(response, "US$62.50")

    def test_an_order_in_pesos_has_no_dollar_total(self):
        self.assertNotContains(self.page_of(self.order), "US$")

    def test_what_the_staff_or_a_customer_typed_is_drawn_as_text(self):
        order = make_order(
            [line("<b>Bistec</b>", "0.500", note="<script>alert(2)</script>")],
            notes="<script>alert(1)</script>",
            customer_name="<img src=x onerror=alert(3)>",
        )

        html = self.page_of(order).content.decode()

        for attack in ("<script>alert", "<b>Bistec", "<img src=x"):
            with self.subTest(attack=attack):
                self.assertNotIn(attack, html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)

    def test_the_sheet_leaves_out_the_phone_and_the_address(self):
        order = make_order(
            ANA_LINES,
            delivery_type="delivery",
            customer_phone="444 123 4567",
            delivery_address={"address": "Calle 1 #2"},
        )

        html = self.page_of(order).content.decode()

        self.assertNotIn("444 123 4567", html)
        self.assertNotIn("Calle 1 #2", html)

    def test_the_sheet_is_one_page_with_one_heading_and_a_captioned_table(self):
        html = self.page_of(self.order).content.decode()

        self.assertIn('<html lang="es-MX">', html)
        self.assertEqual(len(re.findall(r"<h1\b", html)), 1)
        self.assertEqual(len(re.findall(r"<main\b", html)), 1)
        self.assertRegex(html, r"<caption[^>]*>\s*Productos del pedido")
        headers = re.findall(r'<th scope="col">(.*?)</th>', html)
        self.assertEqual(headers, ["N.º", "Corte", "Cantidad", "Indicaciones de preparación"])

    def test_the_sheet_is_never_cached(self):
        response = self.page_of(self.order)

        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_the_sheet_links_back_to_the_order(self):
        back = reverse("ventas:pedido_detalle", args=[self.order.pk])

        self.assertContains(self.page_of(self.order), f'href="{back}"')


class ComandaAssetsTests(ComandaTestCase):
    """The CSP admits only what the site serves, so the sheet brings its own files."""

    def test_the_page_keeps_to_the_csp_of_the_panel(self):
        response = self.page_of(self.order)
        csp = directives(response.headers["Content-Security-Policy"])
        html = response.content.decode()

        self.assertEqual(csp["style-src"], ["'self'"])
        self.assertEqual(csp["script-src"], ["'self'"])
        self.assertNotIn("<style", html)
        self.assertNotIn(" style=", html)
        self.assertNotIn("javascript:", html)
        self.assertIsNone(re.search(r"\son[a-z]+\s*=", html))
        scripts = re.findall(r"<script\b[^>]*>", html)
        self.assertEqual(len(scripts), 1)
        self.assertIn('src="/static/comanda/comanda.js"', scripts[0])

    def test_the_page_links_its_own_stylesheet(self):
        self.assertContains(
            self.page_of(self.order),
            '<link rel="stylesheet" href="/static/comanda/comanda.css">',
            html=True,
        )

    def test_the_print_button_is_hidden_until_the_script_runs_and_never_printed(self):
        html = self.page_of(self.order).content.decode()

        self.assertRegex(html, r"<button\b[^>]*\bdata-imprimir\b[^>]*\bhidden\b[^>]*>")
        self.assertRegex(html, r'<nav class="[^"]*\bno-imprimir\b[^"]*"')

    def test_the_stylesheet_keeps_each_row_whole_and_hides_the_toolbar_when_printing(self):
        css = static_text("comanda/comanda.css")

        self.assertIn("@media print", css)
        printed = css[css.index("@media print") :]
        self.assertIn("break-inside: avoid", printed)
        self.assertRegex(printed, r"\.no-imprimir\s*\{[^}]*display:\s*none")

    def test_a_word_is_only_split_in_the_note_where_anything_can_be_typed(self):
        """«Arrache-ra» on a phone: with `anywhere` a column may be narrower than its words."""
        css = static_text("comanda/comanda.css")
        wraps = re.findall(r"([^{}]+)\{[^{}]*overflow-wrap:\s*([a-z-]+)", css)
        rules = {selector.split("*/")[-1].strip(): value for selector, value in wraps}

        self.assertEqual(rules[".renglones th,\n.renglones td"], "break-word")
        self.assertEqual(rules[".renglones .indicaciones"], "anywhere")

    def test_the_shading_prints_and_is_light_enough_for_black_text_in_black_and_white(self):
        css = static_text("comanda/comanda.css")
        printed = css[css.index("@media print") :]
        shade = re.search(r"--sombra:\s*#([0-9a-fA-F]{6})", css).group(1)
        ink = re.search(r"--tinta:\s*#([0-9a-fA-F]{6})", css).group(1)

        self.assertIn("print-color-adjust: exact", printed)
        contrast = (luminance(shade) + 0.05) / (luminance(ink) + 0.05)
        self.assertGreaterEqual(contrast, 7)

    def test_the_script_only_wires_the_print_button(self):
        js = static_text("comanda/comanda.js")

        self.assertIn("[data-imprimir]", js)
        self.assertIn("window.print()", js)
        for sink in ("innerHTML", "eval(", "document.write", "fetch("):
            with self.subTest(sink=sink):
                self.assertNotIn(sink, js)


class ComandaAccessTests(ComandaTestCase):
    """The sheet carries a customer's name and what they bought: panel admins only."""

    def test_the_route_is_guarded_by_the_panel_guard(self):
        view = resolve(self.url_of(self.order)).func

        self.assertTrue(getattr(view, "panel_admin_required", False))

    def test_an_anonymous_visitor_is_sent_to_the_access_bridge_whatever_the_method(self):
        self.client.logout()

        for method in ("get", "head", "post", "delete"):
            with self.subTest(method=method):
                response = getattr(self.client, method)(self.url_of(self.order))

                self.assertRedirects(
                    response, reverse("panel:acceso"), fetch_redirect_response=False
                )

    def test_a_signed_in_user_without_a_panel_role_is_sent_there_too(self):
        self.client.logout()
        self.client.force_login(get_user_model().objects.create_user("a-customer"))

        response = self.client.get(self.url_of(self.order))

        self.assertRedirects(response, reverse("panel:acceso"), fetch_redirect_response=False)

    def test_a_customer_of_the_store_is_refused_a_panel_session_and_stays_out(self):
        self.client.logout()
        customer_id = uuid.uuid4()
        insert_profile(customer_id, "customer")

        self.assertEqual(hand_off(self.client, customer_id).status_code, 403)
        response = self.client.get(self.url_of(self.order))

        self.assertRedirects(response, reverse("panel:acceso"), fetch_redirect_response=False)
        self.assertNotContains(response, "Ana Pérez", status_code=302)

    def test_an_order_that_does_not_exist_is_a_404(self):
        response = self.client.get(reverse("orders:comanda", args=[uuid.uuid4()]))

        self.assertEqual(response.status_code, 404)

    def test_the_sheet_answers_get_and_head_and_refuses_the_other_methods(self):
        url = self.url_of(self.order)

        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.head(url).status_code, 200)
        for method in ("post", "put", "patch", "delete"):
            with self.subTest(method=method):
                self.assertEqual(getattr(self.client, method)(url).status_code, 405)


class OrderDetailLinkTests(ComandaTestCase):
    def test_the_order_detail_page_links_to_the_comanda(self):
        response = self.client.get(reverse("ventas:pedido_detalle", args=[self.order.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{self.url_of(self.order)}"')
        self.assertContains(response, "Imprimir comanda")

    def test_the_link_is_one_and_the_page_keeps_its_other_actions(self):
        response = self.client.get(reverse("ventas:pedido_detalle", args=[self.order.pk]))
        html = response.content.decode()

        self.assertEqual(html.count("Imprimir comanda"), 1)
        self.assertContains(response, reverse("ventas:nueva"))
