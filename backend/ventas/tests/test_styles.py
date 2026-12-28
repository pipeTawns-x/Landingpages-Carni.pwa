"""Tests of the styles of the sales pages.

The panel stylesheet is compiled with Tailwind inside Docker and committed, so a class that it
does not define draws nothing. The sales pages use Tailwind utilities only: the hand-written
`static/ventas/ventas.css` and its `v-` classes are gone; these tests keep them gone.
"""

import re
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import SimpleTestCase

from panel.test_stylesheet import classes_missing_from
from ventas.templatetags.vite import vite_styles

TEMPLATES = Path(settings.BASE_DIR) / "ventas" / "templates" / "ventas"
PANEL_CSS = "panel/panel.css"
# Plain CSS that panel/base.html links on every panel page (the glass surfaces and buttons).
GLASS_CSS = "panel/vidrio.css"
# The shared pieces of the panel and the sheet of its two pages with islands.
PIECES_CSS, OPERATIONS_CSS = "panel/piezas.css", "panel/operaciones.css"
# The public store templates live in ventas/tienda/ and have their own tests.
# index.html and productos.html are the store's real pages: they are styled by the Vite build
# (Bootstrap and the site's own CSS, see test_landing.py and test_products_page.py), not by the
# panel's Tailwind stylesheet. acceso.html is the third one (T5, tested in test_acceso_page.py).
VITE_STYLED_TEMPLATES = {"index.html", "productos.html", "acceso.html"}
PANEL_TEMPLATES = sorted(
    path for path in TEMPLATES.glob("*.html") if path.name not in VITE_STYLED_TEMPLATES
)
V_CLASS = re.compile(r"""class="[^"]*(?<![\w-])v-[a-z]""")

# The React islands of the panel (the sales chart and the package builder) are drawn inside its
# pages, so they are styled by the same committed stylesheet (assets/panel.css lists their sources).
ISLAND_FOLDERS = ("ventas", "paquetes")
ISLAND_SOURCES = sorted(
    path
    for folder in ISLAND_FOLDERS
    for path in (Path(settings.BASE_DIR).parent / "src" / folder).rglob("*.ts*")
    if "__tests__" not in path.parts
)
ISLAND_COMPONENTS = [path for path in ISLAND_SOURCES if path.suffix == ".tsx"]
CLASS_NAME = re.compile(r"""className=(?:"([^"]*)"|\{`([^`]*)`\})""")
# className={NAME}: its classes are written apart, in a constant, a map or a function.
CLASS_BY_NAME = re.compile(r"className=\{\w+\}")
CLASSES_APART = re.compile(
    r"""['"]((?:[^'"`{}\n]*\s)?(?:bg|text|border|rounded|size|animate|h|w)-[^'"`{}\n]*)['"]"""
)
EXPRESSION = re.compile(r"\$\{([^}]*)\}")
QUOTED = re.compile(r"""(?:'([^']*)'|"([^"]*)")""")
# Tailwind writes no rule for these two: `group-*` and `peer-*` only look for them.
TAILWIND_MARKERS = {"group", "peer"}


def read_static(path):
    found = finders.find(path)
    if found is None:
        raise AssertionError(f"{path} is not served by the static finders")
    return Path(found).read_text(encoding="utf-8")


def class_attributes(component):
    """Rewrite each `className` of a component as the `class` that `classes_missing_from` reads.

    A template literal keeps its fixed classes and every quoted class inside its `${...}`, so both
    sides of a condition are checked.
    """
    values = [
        plain
        or EXPRESSION.sub(lambda found: " ".join(map("".join, QUOTED.findall(found[1]))), template)
        for plain, template in CLASS_NAME.findall(component)
    ]
    return "".join(f'<p class="{value}">' for value in values)


class SalesStylesTests(SimpleTestCase):
    def test_the_hand_written_stylesheet_is_gone(self):
        self.assertIsNone(finders.find("ventas/ventas.css"))

    def test_no_template_of_the_sales_pages_links_it_or_uses_a_v_class(self):
        self.assertGreaterEqual(len(PANEL_TEMPLATES), 4)
        for template in PANEL_TEMPLATES:
            html = template.read_text(encoding="utf-8")
            with self.subTest(template=template.name):
                self.assertNotIn("ventas.css", html)
                self.assertIsNone(V_CLASS.search(html))

    def test_every_class_of_every_template_is_defined_in_the_panel_stylesheet(self):
        css = read_static(PANEL_CSS) + read_static(GLASS_CSS) + read_static(PIECES_CSS)

        for template in PANEL_TEMPLATES:
            with self.subTest(template=template.name):
                markup = template.read_text(encoding="utf-8")
                declared = re.findall(r"{% static '(panel/[a-z-]+\.css)' %}", markup)
                loaded = css + "".join(read_static(path) for path in declared)
                self.assertEqual(classes_missing_from(loaded, markup), [])

    def test_the_steps_of_the_bars_are_classes_of_the_stylesheet(self):
        css = read_static(PANEL_CSS)
        for template in ("_step_h.html", "_step_w.html"):
            prefix = "h" if template == "_step_h.html" else "w"
            for step in range(1, 11):
                with self.subTest(template=template, step=step):
                    name = f".{prefix}-\\[{step * 10}\\%\\]"
                    self.assertIn(name, css)


class SalesIslandStylesTests(SimpleTestCase):
    """An island has no stylesheet of its own: a class the panel's does not define draws nothing."""

    def test_every_class_of_every_component_is_defined_in_the_panel_stylesheet(self):
        css = "".join(map(read_static, (PANEL_CSS, GLASS_CSS, PIECES_CSS, OPERATIONS_CSS)))
        for folder in ISLAND_FOLDERS:
            with self.subTest(folder=folder):
                found = [path for path in ISLAND_COMPONENTS if folder in path.parts]
                self.assertGreaterEqual(len(found), 5)

        for path in ISLAND_COMPONENTS:
            with self.subTest(component=path.name):
                component = path.read_text(encoding="utf-8")
                # A className written in a way the patterns cannot read would go unchecked.
                read = CLASS_NAME.findall(component) + CLASS_BY_NAME.findall(component)
                self.assertEqual(len(read), component.count("className="))
                missing = classes_missing_from(css, class_attributes(component))
                self.assertEqual([name for name in missing if name not in TAILWIND_MARKERS], [])

    def test_the_classes_written_apart_from_a_class_name_are_defined_too(self):
        css = "".join(map(read_static, (PANEL_CSS, GLASS_CSS, PIECES_CSS, OPERATIONS_CSS)))
        apart = {
            path.name: CLASSES_APART.findall(path.read_text(encoding="utf-8"))
            for path in ISLAND_SOURCES
        }
        # A constant, a map in a plain module and a function: the three places that have them.
        for name, classes in (
            ("GraficaVentas.tsx", "hover:bg-surface-3"),
            ("colores.ts", "bg-chart-blue"),
            ("CifraGrande.tsx", "text-"),
        ):
            with self.subTest(source=name):
                self.assertIn(classes, " ".join(apart[name]))

        for name, lists in apart.items():
            with self.subTest(source=name):
                missing = classes_missing_from(css, f'<p class="{" ".join(lists)}">')
                self.assertEqual([word for word in missing if word not in TAILWIND_MARKERS], [])

    def test_both_sides_of_a_condition_are_read_with_either_quote(self):
        for component in (
            "<p className={`h-full ${first ? 'bg-red' : 'bg-sand'}`} />",
            '<p className={`h-full ${first ? "bg-red" : "bg-sand"}`} />',
        ):
            with self.subTest(component=component):
                self.assertEqual(class_attributes(component), '<p class="h-full bg-red bg-sand">')


# despedida.html is styled by the Vite shell (css/pages/despedida.css, checked by
# tests/visual/despedida.test.cjs), not by the store's Tailwind stylesheet.
VITE_STYLED_STORE_TEMPLATES = {"despedida.html"}
STORE_TEMPLATES = sorted(
    path
    for path in (TEMPLATES / "tienda").glob("*.html")
    if path.name not in VITE_STYLED_STORE_TEMPLATES
)
STORE_CSS = "tienda/tienda.css"
# Sheets that a store page links on its own, next to the store stylesheet: carrito.html links
# tienda/carrito.css in `head_extra`, and its partial _carrito.html renders inside that page.
PAGE_CSS = {
    "carrito.html": ("tienda/carrito.css",),
    "_carrito.html": ("tienda/carrito.css",),
}


def page_sheets(name):
    """The sheets a store page draws with, besides the store stylesheet.

    base.html also takes the store's scene and its light from the Vite shell, whose file names
    change with each build, so they are read from the manifest.
    """
    shell = str(vite_styles("src/entry/shell.ts")) if name == "base.html" else ""
    return [*PAGE_CSS.get(name, ()), *re.findall(r'href="/static/([^"]+)"', shell)]


class StoreStylesTests(SimpleTestCase):
    """The store pages compile their own stylesheet: a class it does not define draws nothing."""

    def test_every_class_of_every_store_template_is_defined_in_the_store_stylesheet(self):
        store_css = read_static(STORE_CSS)
        self.assertGreaterEqual(len(STORE_TEMPLATES), 10)

        for template in STORE_TEMPLATES:
            with self.subTest(template=template.name):
                css = "\n".join([store_css, *map(read_static, page_sheets(template.name))])
                missing = classes_missing_from(css, template.read_text(encoding="utf-8"))
                # `bento-{{ tile.slot }}` leaves `bento-` once the template tag is dropped.
                self.assertEqual([name for name in missing if not name.endswith("-")], [])


class StoreTokenContractTests(SimpleTestCase):
    """The tokens say how each colour may be used (assets/tokens.css): the hairline border is
    never the border of a control (1.88:1, below the 3:1 of WCAG 1.4.11) and the fill red is
    never text (about 4.1:1 on the background; `red-text` is the red for words)."""

    CONTROL = re.compile(r"<(?:input|select|textarea)\b[^>]*>")

    def test_no_control_uses_the_hairline_border(self):
        for template in STORE_TEMPLATES:
            html = template.read_text(encoding="utf-8")
            for tag in self.CONTROL.findall(html):
                with self.subTest(template=template.name, tag=tag[:60]):
                    self.assertNotRegex(tag, r"\bborder-border(?![-\w])")

    def test_red_is_never_used_as_a_text_colour(self):
        for template in STORE_TEMPLATES:
            with self.subTest(template=template.name):
                self.assertNotRegex(
                    template.read_text(encoding="utf-8"), r"(?<![-\w:])text-red(?![-\w])"
                )
