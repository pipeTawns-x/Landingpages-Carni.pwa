"""UI tests of the four new sections of the panel: Lealtad, Asistente, Agenda and Productividad.

`backend` adds their views (panel:lealtad, panel:asistente, panel:agenda, panel:productividad);
the templates are rendered here directly. Until a page has real data in its context, it shows
example cards that say they are an example (data-example="true" and the word "Ejemplo"), never
the in-development page. Each test names the owner's content for that section.
"""

import re
from decimal import Decimal

from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse

PAGES = {
    "lealtad": "Lealtad",
    "asistente": "Asistente",
    "agenda": "Agenda",
    "productividad": "Productividad",
}
FORBIDDEN = ("<script", "<style", " style=", " onclick=", "javascript:", "proximamente")


def render(name, **context):
    request = RequestFactory().get(f"/panel/{name}/")
    request.resolver_match = None
    request.user = None
    return render_to_string(f"panel/{name}.html", context, request=request)


def text_of(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


class NewSectionsTests(SimpleTestCase):
    def test_each_page_has_its_title_and_heading(self):
        for name, label in PAGES.items():
            with self.subTest(page=name):
                html = render(name)
                self.assertIn(f"<title>{label} · Panel", html)
                self.assertRegex(html, rf"<h1[^>]*>\s*{label}\s*</h1>")

    def test_without_data_each_page_shows_examples_that_say_so(self):
        for name in PAGES:
            with self.subTest(page=name):
                html = render(name)
                self.assertIn('data-example="true"', html)
                self.assertIn("Ejemplo", html)

    def test_no_page_has_script_inline_style_or_the_in_development_page(self):
        for name in PAGES:
            for forbidden in FORBIDDEN:
                with self.subTest(page=name, forbidden=forbidden):
                    self.assertNotIn(forbidden, render(name))

    def test_lealtad_shows_levels_rules_percentage_and_point_value_in_mxn(self):
        text = text_of(render("lealtad"))

        for fragment in ("Niveles", "Reglas", "% de lo comprado", "Valor del punto", "MXN"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)

    def test_asistente_turns_business_context_into_suggestions(self):
        text = text_of(render("asistente"))

        for fragment in ("Sugerencias de hoy", "Stock bajo", "Pedidos atrasados"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)

    def test_agenda_lists_today_deliveries_and_pickups(self):
        text = text_of(render("agenda"))

        for fragment in ("Hoy", "Recoger en tienda", "Envío a domicilio"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)

    def test_productividad_shows_time_to_ready_late_orders_and_orders_by_status(self):
        text = text_of(render("productividad"))

        for fragment in (
            "De pagado a listo",
            "Pedidos atrasados",
            "Pedidos por estado",
            "Por trabajador",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)


class ExampleTilesTests(SimpleTestCase):
    def test_every_example_number_tile_says_it_is_an_example(self):
        for name in ("lealtad", "productividad"):
            html = render(name)
            summary = re.search(
                r'<ul[^>]*aria-label="Resumen de ejemplo".*?</ul>', html, flags=re.S
            )
            tiles = re.findall(r"<li.*?</li>", summary.group(0), flags=re.S)
            with self.subTest(page=name):
                self.assertEqual(len(tiles), 4)
                for tile in tiles:
                    self.assertIn(">Ejemplo</span>", tile)


class RealContextTests(SimpleTestCase):
    """With `backend`'s real context, the real rows replace the examples (fixtures below)."""

    def test_productividad_draws_the_real_numbers_and_keeps_only_the_missing_one_as_example(self):
        productivity = {
            "avg_paid_to_ready_min": None,
            "late_count": 3,
            "late_after_minutes": 240,
            "orders_today": 11,
            "delivered_today": 7,
            "by_status": [
                {"status": "confirmed", "label": "Pagado", "count": 2},
                {"status": "preparing", "label": "En preparación", "count": 1},
                {"status": "ready", "label": "Listo", "count": 1},
                {"status": "delivered", "label": "Entregado", "count": 7},
            ],
        }

        html = render("productividad", productivity=productivity)
        tiles = re.findall(
            r"<li.*?</li>",
            re.search(r'<ul[^>]*aria-label="Resumen".*?</ul>', html, flags=re.S).group(0),
            flags=re.S,
        )
        text = [text_of(t) for t in tiles]

        self.assertIn("Ejemplo", text[0])  # De pagado a listo: no data yet.
        self.assertIn("3", text[1])
        self.assertIn("más de 4 h", text[1])
        self.assertIn("11", text[2])
        self.assertIn("7", text[3])
        for tile in text[1:]:
            self.assertNotIn("Ejemplo", tile)
        estados = section_of(html, "estados-titulo")
        self.assertIn("Entregado 7", text_of(estados))
        self.assertNotIn("Ejemplo", estados)
        self.assertIn("Ejemplo", section_of(html, "trabajador-titulo"))

    def test_agenda_lists_the_real_orders_and_links_them(self):
        import datetime

        from django.utils import timezone

        rows = [
            {
                "at": timezone.make_aware(datetime.datetime(2026, 11, 28, 10, 30)),
                "label": "Lucía Hernández",
                "kind": "delivery",
                "order_url": "/panel/ventas/pedidos/abc/",
            }
        ]

        card = section_of(render("agenda", agenda_today=rows), "hoy-titulo")

        self.assertIn("10:30", card)
        self.assertIn("Lucía Hernández", card)
        self.assertIn("Envío a domicilio", card)
        self.assertIn('href="/panel/ventas/pedidos/abc/"', card)
        self.assertNotIn("Ejemplo", card)

    def test_an_empty_agenda_says_so(self):
        card = section_of(render("agenda", agenda_today=[]), "hoy-titulo")

        self.assertIn("No quedan entregas ni recolecciones pendientes hoy.", card)
        self.assertNotIn("Ejemplo", card)

    def test_asistente_draws_the_real_suggestions(self):
        suggestions = [
            {
                "kind": "low_stock",
                "title": "Stock bajo: Arrachera",
                "text": "Quedan 2 kg.",
                "url": "/panel/inventario/",
            }
        ]

        card = section_of(render("asistente", suggestions=suggestions), "sugerencias-titulo")

        self.assertIn("Stock bajo: Arrachera", card)
        self.assertIn("Quedan 2 kg.", card)
        self.assertIn('href="/panel/inventario/"', card)
        self.assertNotIn("Ejemplo", card)

    def test_each_suggestion_link_names_where_it_goes(self):
        suggestions = [
            {"kind": "low_stock", "title": "a", "text": "b", "url": "/panel/inventario/"},
            {"kind": "late", "title": "a", "text": "b", "url": "/panel/pedidos/"},
            {"kind": "slow_mover", "title": "a", "text": "b", "url": "/panel/descuentos/"},
        ]

        card = section_of(render("asistente", suggestions=suggestions), "sugerencias-titulo")
        links = re.findall(r"<a[^>]*>([^<]+)</a>", card)

        self.assertEqual(links, ["Ir a Inventario", "Ir a Pedidos", "Ir a Descuentos"])

    def test_without_suggestions_the_asistente_says_so(self):
        card = section_of(render("asistente", suggestions=[]), "sugerencias-titulo")

        self.assertIn("Nada que sugerir por ahora.", card)
        self.assertNotIn("Ejemplo", card)


def section_of(html, heading_id):
    match = re.search(
        rf'<section[^>]*aria-labelledby="{heading_id}".*?</section>', html, flags=re.S
    )
    return match.group(0) if match else ""


LOYALTY = {
    "settings": {
        "point_value_mxn": Decimal("0.10"),
        "min_order_mxn": Decimal("200.00"),
        "is_active": True,
    },
    "tiers": [
        {"id": 1, "name": "Bronce", "min_spend_mxn": Decimal("0.00"), "earn_pct": Decimal("1.00")},
        {"id": 2, "name": "Oro", "min_spend_mxn": Decimal("8000.00"), "earn_pct": Decimal("3.00")},
    ],
    "customers": [
        {
            "user_id": "u-1",
            "full_name": "Lucía Hernández",
            "points": 420,
            "lifetime_spend_mxn": Decimal("9100.00"),
            "tier_name": "Oro",
        }
    ],
    "stats": {"customers": 1, "points_total": 420},
}


def form_named(html, name):
    match = re.search(rf'<form[^>]*data-form="{name}".*?</form>', html, flags=re.S)
    return match.group(0) if match else ""


class LealtadRealTests(SimpleTestCase):
    """`backend`'s loyalty context (datos' tables) and its four forms, all wired."""

    def test_settings_tiers_customers_and_stats_replace_the_examples(self):
        html = render("lealtad", loyalty=LOYALTY)
        text = text_of(html)

        self.assertNotIn('data-example="true"', html)
        self.assertNotIn("Ejemplo", text)
        self.assertIn("Valor del punto $0.10 MXN", text)
        self.assertIn("Compra mínima $200.00 MXN", text)
        self.assertIn("Oro $8000.00 MXN 3.00 %", text)
        self.assertIn("Lucía Hernández", text)
        self.assertIn("420", text)

    def test_a_program_that_is_off_says_so_and_one_on_does_not(self):
        off = {**LOYALTY, "settings": {**LOYALTY["settings"], "is_active": False}}

        self.assertIn("Programa apagado", text_of(render("lealtad", loyalty=off)))
        self.assertNotIn("Programa apagado", text_of(render("lealtad", loyalty=LOYALTY)))

    def test_the_four_forms_post_to_their_endpoints(self):
        html = render("lealtad", loyalty=LOYALTY)

        for name, fields in (
            ("lealtad_ajustes", ("point_value_mxn", "min_order_mxn", "is_active")),
            ("lealtad_nivel", ("id", "name", "min_spend_mxn", "earn_pct")),
            ("lealtad_puntos", ("user_id", "points", "note")),
            ("lealtad_nivel_borrar", ("id",)),
        ):
            form = form_named(html, name)
            with self.subTest(form=name):
                self.assertIn(f'action="{reverse(f"panel:{name}")}"', form)
                for field in fields:
                    self.assertIn(f'name="{field}"', form)
                self.assertNotRegex(form, r"<(fieldset|button)[^>]*\sdisabled[\s>]")

    def test_each_tier_has_its_own_delete_button(self):
        html = render("lealtad", loyalty=LOYALTY)

        deletes = re.findall(
            r'<form[^>]*data-form="lealtad_nivel_borrar".*?</form>', html, flags=re.S
        )
        self.assertEqual(len(deletes), 2)
        self.assertIn('name="id" value="2"', deletes[1])
        self.assertIn("Borrar nivel Oro", deletes[1])

    def test_adjusting_points_needs_a_note(self):
        form = form_named(render("lealtad", loyalty=LOYALTY), "lealtad_puntos")

        self.assertRegex(form, r'<input[^>]*name="note"[^>]*required')


class ReadyTimeTileTests(SimpleTestCase):
    def test_a_real_average_replaces_the_example_tile(self):
        productivity = {
            "avg_paid_to_ready_min": 18,
            "late_count": 0,
            "late_after_minutes": 240,
            "orders_today": 4,
            "delivered_today": 2,
            "by_status": [],
        }

        html = render("productividad", productivity=productivity)
        summary = re.search(r'<ul[^>]*aria-label="Resumen".*?</ul>', html, flags=re.S).group(0)
        first = text_of(re.findall(r"<li.*?</li>", summary, flags=re.S)[0])

        self.assertIn("18 min", first)
        self.assertIn("Promedio de los pedidos que llegaron a Listo", first)
        self.assertNotIn("Ejemplo", first)
