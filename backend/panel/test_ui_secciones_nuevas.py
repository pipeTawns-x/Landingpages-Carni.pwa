"""UI tests of the four new sections of the panel: Lealtad, Asistente, Agenda and Productividad.

`backend` adds their views (panel:lealtad, panel:asistente, panel:agenda, panel:productividad);
the templates are rendered here directly. Until a page has real data in its context, it shows
example cards that say they are an example (data-example="true" and the word "Ejemplo"), never
the in-development page. Each test names the owner's content for that section.
"""

import re

from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase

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
