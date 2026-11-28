"""UI tests of the Inventario of the panel (panel/inventario.html), round 2 of the redesign.

The template follows the round-2 contract agreed with `backend`: the view `panel:inventario`
passes `products`, `movements`, `ledger_ok`, `ledger_mismatches` and `cut_sources`, and five
POST forms go to `panel:inv_recibir`, `inv_conteo`, `inv_traspasar`, `inv_despiece` and
`inv_disponibilidad`. The template is rendered here with that context (fixtures, not store data)
so its behaviour is pinned before the view exists; while a URL name does not resolve, its form is
drawn disabled with the reason, never hidden.

Owner rules covered: "Recibí" (+quantity) is the main action and the admin types what arrived
(rule 4: "escribe 4, no 9"); the physical count needs a reason; pieces are whole numbers only
(rule 5); the panel warns when products.stock does not match the ledger (rule 4).
"""

import datetime
import re
from decimal import Decimal
from unittest import mock

from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase
from django.urls import NoReverseMatch, resolve, reverse
from django.utils import timezone

REAL_REVERSE = reverse

FIXTURE_PRODUCTS = [
    {
        "id": 1,
        "name": "Arrachera",
        "unit": "kg",
        "stock": Decimal("3.000"),
        "availability": "available",
        "available_from": None,
        "is_low": True,
    },
    {
        "id": 2,
        "name": "Pollo entero",
        "unit": "piece",
        "stock": 12,
        "availability": "out_until_notice",
        "available_from": None,
        "is_low": False,
    },
    {
        "id": 3,
        "name": "Chorizo",
        "unit": "kg",
        "stock": Decimal("0.000"),
        "availability": "available_from",
        "available_from": datetime.time(14, 0),
        "is_low": True,
    },
]
FIXTURE_MOVEMENTS = [
    {
        "product_name": "Arrachera",
        "delta": Decimal("4.000"),
        "reason": "purchase",
        "note": "Proveedor Rancho",
        "staff_ref": "admin",
        "created_at": timezone.make_aware(datetime.datetime(2026, 11, 28, 9, 30)),
        "via_product_name": None,
    },
    {
        "product_name": "Pechuga",
        "delta": Decimal("2.400"),
        "reason": "cut",
        "note": "3 pollos",
        "staff_ref": "admin",
        "created_at": timezone.make_aware(datetime.datetime(2026, 11, 28, 10, 0)),
        "via_product_name": "Pollo entero",
    },
]
FIXTURE_CUTS = [
    {
        "id": 2,
        "name": "Pollo entero",
        "outputs": [
            {"id": 10, "name": "Pechuga"},
            {"id": 11, "name": "Pierna"},
            {"id": 12, "name": "Alitas"},
        ],
    },
]
FORMS = ("inv_recibir", "inv_conteo", "inv_traspasar", "inv_despiece", "inv_disponibilidad")
# Wired by `backend` (panel/test_inventario_forms.py); the other two wait on SQL from `datos`.
WIRED = ("inv_recibir", "inv_conteo", "inv_traspasar", "inv_disponibilidad", "inv_despiece")
NOT_WIRED = ()


def render(**overrides):
    context = {
        "products": FIXTURE_PRODUCTS,
        "movements": FIXTURE_MOVEMENTS,
        "ledger_ok": True,
        "ledger_mismatches": [],
        "cut_sources": FIXTURE_CUTS,
        **overrides,
    }
    request = RequestFactory().get("/panel/inventario/")
    request.resolver_match = resolve("/panel/inventario/")
    request.user = None
    return render_to_string("panel/inventario.html", context, request=request)


def form_for(html, name):
    """The <form> whose data-form attribute is `name`."""
    match = re.search(rf'<form[^>]*data-form="{name}".*?</form>', html, flags=re.S)
    return match.group(0) if match else ""


def fake_reverse(viewname, *args, **kwargs):
    """Resolve the five round-2 names as if `backend` had wired them."""
    short = viewname.split(":")[-1]
    if short in FORMS:
        return f"/panel/inventario/{short}/"
    return REAL_REVERSE(viewname, *args, **kwargs)


class InventarioTemplateTests(SimpleTestCase):
    def test_it_is_the_inventario_page_and_recibi_is_the_main_action(self):
        html = render()

        self.assertIn("<title>Inventario · Panel", html)
        self.assertRegex(html, r"<h1[^>]*>\s*Inventario\s*</h1>")
        forms = re.findall(r'data-form="([a-z_]+)"', html)
        self.assertEqual(forms[0], "inv_recibir")
        self.assertIn(">Recibí</h2>", form_for(html, "inv_recibir"))

    def test_recibi_asks_only_for_what_arrived(self):
        form = form_for(render(), "inv_recibir")

        self.assertRegex(form, r'<select[^>]*name="product_id"')
        self.assertRegex(form, r'<input[^>]*name="qty"[^>]*required')
        self.assertRegex(form, r'<input[^>]*name="note"')
        self.assertIn("Escribe solo lo que llegó", form)

    def test_the_physical_count_needs_a_reason(self):
        form = form_for(render(), "inv_conteo")

        self.assertRegex(form, r'name="qty"')
        self.assertRegex(form, r'<(input|textarea)[^>]*name="reason"[^>]*required')

    def test_the_transfer_has_both_products_and_a_reason(self):
        form = form_for(render(), "inv_traspasar")

        for field in ("from_id", "to_id", "qty", "to_qty", "reason"):
            with self.subTest(field=field):
                self.assertIn(f'name="{field}"', form)

    def test_the_cut_lists_the_outputs_of_its_source_and_needs_a_note(self):
        form = form_for(render(), "inv_despiece")

        self.assertIn('name="source_id"', form)
        self.assertIn('name="source_qty"', form)
        for output in ("Pechuga", "Pierna", "Alitas"):
            with self.subTest(output=output):
                self.assertIn(output, form)
        self.assertEqual(form.count('name="output_id"'), 3)
        self.assertEqual(form.count('name="output_qty"'), 3)
        self.assertRegex(form, r'<(input|textarea)[^>]*name="note"[^>]*required')

    def test_availability_offers_the_two_owner_states_and_a_time(self):
        form = form_for(render(), "inv_disponibilidad")

        self.assertIn('value="out_until_notice"', form)
        self.assertIn("Sin stock hasta nuevo aviso", form)
        self.assertIn('value="available_from"', form)
        self.assertRegex(form, r'<input[^>]*type="time"[^>]*name="available_from"')

    def test_the_wired_forms_post_for_real_and_the_others_stay_disabled(self):
        html = render()

        for name in WIRED:
            with self.subTest(form=name):
                form = form_for(html, name)
                self.assertIn(f'action="{reverse(f"panel:{name}")}"', form)
                self.assertNotRegex(form, r"<fieldset[^>]*disabled")
                self.assertNotIn("Esta acción aún no está conectada al servidor.", form)
        for name in NOT_WIRED:
            with self.subTest(form=name):
                form = form_for(html, name)
                self.assertRegex(form, r"<fieldset[^>]*disabled")
                self.assertIn("Esta acción aún no está conectada al servidor.", form)

    def test_the_transfer_accepts_an_empty_incoming_quantity(self):
        form = form_for(render(), "inv_traspasar")

        self.assertNotRegex(form, r'<input[^>]*name="to_qty"[^>]*required')
        self.assertIn("Vacío = la misma cantidad que sale.", form)

    def test_once_the_endpoints_exist_the_forms_post_to_them(self):
        with mock.patch("django.urls.reverse", side_effect=fake_reverse):
            html = render()

        for name in FORMS:
            with self.subTest(form=name):
                form = form_for(html, name)
                self.assertIn(f'action="/panel/inventario/{name}/"', form)
                self.assertIn('method="post"', form)
                self.assertIn("csrfmiddlewaretoken", form)
                self.assertNotRegex(form, r"<fieldset[^>]*disabled")

    def test_the_stock_table_shows_each_product_with_its_unit_and_availability(self):
        html = render()
        table = re.search(r'<table[^>]*data-table="stock".*?</table>', html, flags=re.S).group(0)

        self.assertIn("<caption", table)
        self.assertIn("<thead", table)
        self.assertIn("Arrachera", table)
        self.assertIn("3.000 kg", table)
        self.assertIn("12 pz", table)
        self.assertIn("Sin stock hasta nuevo aviso", table)
        self.assertIn("Disponible a partir de 14:00", table)
        self.assertIn("Stock bajo", table)

    def test_pieces_are_whole_numbers_in_the_hints(self):
        self.assertIn("Piezas: solo números enteros.", form_for(render(), "inv_recibir"))

    def test_when_the_ledger_does_not_match_the_panel_says_so(self):
        html = render(
            ledger_ok=False,
            ledger_mismatches=[
                {"name": "Arrachera", "stock": Decimal("3.000"), "ledger_sum": Decimal("2.500")}
            ],
        )

        alert = re.search(r'<section[^>]*role="alert".*?</section>', html, flags=re.S)
        self.assertIsNotNone(alert)
        self.assertIn("no cuadra con el libro", alert.group(0))
        self.assertIn("Arrachera", alert.group(0))
        self.assertIn("2.500", alert.group(0))

    def test_when_the_ledger_matches_there_is_no_alert(self):
        self.assertNotIn('role="alert"', render())

    def test_the_history_lists_the_ledger_with_reason_and_note(self):
        html = render()
        table = re.search(r'<table[^>]*data-table="historial".*?</table>', html, flags=re.S).group(
            0
        )

        self.assertIn("+4.000", table)
        self.assertIn("Recibí", table)
        self.assertIn("Proveedor Rancho", table)
        self.assertIn("Despiece de Pollo entero", table)
        self.assertIn("28/11 09:30", table)

    def test_without_movements_the_history_says_so(self):
        self.assertIn("Aún no hay movimientos en el libro.", render(movements=[]))

    def test_it_has_no_script_or_inline_style(self):
        html = render()

        for forbidden in ("<script", "<style", " style=", " onclick=", "javascript:"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, html)


class NoProximamenteTests(SimpleTestCase):
    def test_the_inventario_template_never_includes_the_in_development_page(self):
        self.assertNotIn("proximamente", render())

    def test_despiece_and_disponibilidad_are_not_wired_yet(self):
        # When `backend` wires one of them this fails: move it from NOT_WIRED to WIRED.
        for name in NOT_WIRED:
            with self.subTest(name=name), self.assertRaises(NoReverseMatch):
                reverse(f"panel:{name}")


class GenericCutFormTests(SimpleTestCase):
    """Any product can be cut into any others (datos' cut_product_stock): without a mapping the
    form offers every product as source and as each output."""

    def test_without_cut_sources_the_cut_form_lets_you_pick_source_and_outputs(self):
        form = form_for(render(cut_sources=[]), "inv_despiece")

        self.assertRegex(form, r'<select[^>]*name="source_id"')
        self.assertIn('name="source_qty"', form)
        self.assertEqual(len(re.findall(r'<select[^>]*name="output_id"', form)), 3)
        self.assertEqual(form.count('name="output_qty"'), 3)
        for product in ("Arrachera", "Pollo entero", "Chorizo"):
            with self.subTest(product=product):
                self.assertIn(product, form)
        self.assertRegex(form, r'<(input|textarea)[^>]*name="note"[^>]*required')
        self.assertIn("Deja vacías las filas que no uses.", form)


class LedgerAlertSizeTests(SimpleTestCase):
    """With the whole catalogue out of balance (a seed with no ledger), the alert stays short."""

    def test_the_alert_counts_the_products_and_folds_the_list(self):
        mismatches = [
            {"name": f"Producto {n}", "stock": Decimal("5.000"), "ledger_sum": Decimal("0")}
            for n in range(40)
        ]

        html = render(ledger_ok=False, ledger_mismatches=mismatches)

        alert = re.search(r'<section[^>]*role="alert".*?</section>', html, flags=re.S).group(0)
        self.assertIn("40 productos no cuadran", alert)
        self.assertRegex(alert, r"<details[^>]*>\s*<summary")
        self.assertIn("Producto 39", alert)
