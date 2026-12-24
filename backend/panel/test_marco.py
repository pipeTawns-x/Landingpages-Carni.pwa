"""The frame of every page of the panel: the scene of the store, the glass on it and the menu.

Eduardo, 2026-12-22: the animated background is back on every view and stays visible («no lo
opaques»), with black text and no dark layer; the panel has nine views; and an old address takes
to the section that replaced it.
"""

import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase
from django.urls import reverse

from panel.inventario import address
from panel.menu import MENU
from ventas.tests.support import SalesTestCase, without_scene_script

NINE = [
    "Inicio",
    "Pedidos",
    "Inventario",
    "Clientes",
    "Asistente",
    "Productividad",
    "BuildAds",
    "ProductAds",
    "Ajustes",
]
GLASS = Path(settings.BASE_DIR) / "static" / "panel" / "vidrio.css"
STILLS = Path(settings.BASE_DIR).parent / "src" / "boutique"


def nav(html, label):
    """The links of a `<nav>` by its name: [(label, href, aria-current)]."""
    start = html.index(f'<nav aria-label="{label}"')
    found = []
    for tag, inside in re.findall(
        r"<a ([^>]*)>(.*?)</a>", html[start : html.index("</nav>", start)], re.S
    ):
        text = " ".join(re.sub(r"<[^>]+>", " ", inside).split())
        current = re.search(r'aria-current="(\w+)"', tag)
        found.append((text, re.search(r'href="([^"]*)"', tag)[1], current and current[1]))
    return found


class EveryViewTests(SalesTestCase):
    def pages(self):
        for entry in MENU:
            with self.subTest(view=entry.label):
                response = self.client.get(reverse(entry.url_name))
                self.assertEqual(response.status_code, 200)
                yield entry, response.content.decode()

    def test_the_scene_of_the_store_is_behind_each_one_and_nothing_dark_is_on_it(self):
        for _, html in self.pages():
            self.assertEqual(html.count('class="boutique-scene"'), 1)
            self.assertRegex(html, r"<body [^>]*data-boutique")
            self.assertNotIn("embers", html)

    def test_none_has_a_script_a_style_or_a_handler_of_its_own_in_the_html(self):
        for _, html in self.pages():
            page = without_scene_script(html)
            self.assertNotRegex(page, r"<script(?![^>]*\bsrc=)(?![^>]*application/json)")
            self.assertNotIn(" style=", page)
            self.assertNotRegex(page, r"\son[a-z]+=\"")

    def test_each_one_marks_its_own_entry_and_needs_no_way_back(self):
        for entry, html in self.pages():
            marked = [label for label, _, current in nav(html, "Secciones del panel") if current]
            self.assertEqual(marked, [entry.label])
            self.assertNotIn('<nav aria-label="Ruta"', html)


class MenuTests(SalesTestCase):
    def test_the_sidebar_has_the_nine_views_in_order(self):
        html = self.client.get(reverse("panel:inicio")).content.decode()

        self.assertEqual([label for label, *_ in nav(html, "Secciones del panel")], NINE)

    def test_the_phone_reaches_the_nine_between_its_bar_and_mas(self):
        html = self.client.get(reverse("panel:mas")).content.decode()
        bar = [entry.label for entry in MENU if entry.on_phone_bar]
        more = [label for label, *_ in nav(html, "Más secciones")]

        self.assertEqual(len(bar), 4)
        self.assertEqual([label for label in NINE if label not in bar], more)

    def test_the_glass_switch_is_in_the_sidebar_and_in_mas(self):
        for name, times in (("panel:inicio", 1), ("panel:mas", 2)):
            with self.subTest(page=name):
                html = self.client.get(reverse(name)).content.decode()
                self.assertEqual(html.count('role="switch"'), times)


class OldAddressesTests(SalesTestCase):
    MOVED = (
        ("panel:entregas", "/panel/pedidos/#entregas"),
        ("panel:agenda", "/panel/asistente/#agenda"),
        ("panel:lealtad", "/panel/clientes/"),
        ("panel:compras", "/panel/inventario/?seccion=entradas"),
        ("panel:descuentos", "/panel/inventario/?seccion=descuentos"),
    )

    def test_each_one_goes_to_the_section_that_replaced_it(self):
        for name, target in self.MOVED:
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual((response.status_code, response["Location"]), (301, target))

    def test_only_the_panel_follows_them(self):
        self.client.logout()
        for name, _ in self.MOVED:
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertRedirects(
                    response, reverse("panel:acceso"), fetch_redirect_response=False
                )


class WayBackTests(SalesTestCase):
    def crumbs(self, url):
        html = self.client.get(url).content.decode()
        self.assertEqual(html.count('aria-label="Ruta"'), 1)
        start = html.index('<nav aria-label="Ruta"')
        text = re.sub(r"<[^>]+>", "|", html[start : html.index("</nav>", start)])
        return [part.strip() for part in text.split("|") if part.strip()]

    def test_the_pages_of_a_product_say_its_name_and_the_way_to_the_inventory(self):
        bistec = self.store["bistec"]
        for name, expected in (
            ("inventory:detail", ["Inventario", "Bistec"]),
            ("inventory:update", ["Inventario", "Bistec", "Editar"]),
            ("inventory:delete", ["Inventario", "Bistec", "Confirmar"]),
        ):
            with self.subTest(page=name):
                self.assertEqual(self.crumbs(reverse(name, args=[bistec.pk])), expected)
        self.assertEqual(self.crumbs(reverse("inventory:create")), ["Inventario", "Nuevo producto"])

    def test_the_pages_of_a_package_go_back_to_the_packages(self):
        html = self.client.get(reverse("inventory:package_create")).content.decode()

        self.assertIn(f'<a href="{address("paquetes")}">Paquetes</a>', html)


# The darkest spot of each still after the 5 px blur of the glass, measured on the 1440 px files.
DARKEST = {1: (18, 2, 1), 2: (18, 3, 1), 3: (21, 4, 0), 4: (20, 4, 1), 5: (20, 3, 0)}
INK = (11, 11, 12)


def luminance(color):
    channels = [
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in color
    ]
    return sum(
        share * value for share, value in zip((0.2126, 0.7152, 0.0722), channels, strict=True)
    )


def ratio(one, other):
    light, dark = sorted((luminance(one), luminance(other)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


class GlassTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.css = GLASS.read_text(encoding="utf-8")

    def tint(self, name, css=None):
        found = re.search(
            rf"{name}: rgb\((\d+) (\d+) (\d+) / ([\d.]+)\)", self.css if css is None else css
        )
        return tuple(int(found[n]) / 255 for n in (1, 2, 3)), float(found[4])

    def behind(self, pixel):
        """What the lens of the glass makes of a pixel of the scene."""
        brightness, contrast = (
            float(re.search(rf"--vidrio-lente: [^;]*{name}\(([\d.]+)\)", self.css)[1])
            for name in ("brightness", "contrast")
        )
        return [(min(1, value / 255 * brightness) - 0.5) * contrast + 0.5 for value in pixel]

    def test_black_text_reads_on_the_darkest_spot_of_the_five_stills(self):
        ink = [value / 255 for value in INK]
        for still, pixel in DARKEST.items():
            self.assertTrue((STILLS / f"{still}-1440.webp").is_file())
            for name in ("--vidrio-tinte", "--vidrio-tinte-barra", "--vidrio-tinte-denso"):
                with self.subTest(still=still, glass=name):
                    color, alpha = self.tint(name)
                    pane = [
                        alpha * over + (1 - alpha) * under
                        for over, under in zip(color, self.behind(pixel), strict=True)
                    ]
                    self.assertGreaterEqual(ratio(pane, ink), 4.5)

    def test_the_glass_lets_the_scene_through(self):
        for name in ("--vidrio-tinte", "--vidrio-tinte-barra", "--vidrio-tinte-denso"):
            with self.subTest(glass=name):
                self.assertLess(self.tint(name)[1], 0.7)
        self.assertRegex(self.css, r"\.boutique-scene::after \{\s*content: none;")

    def test_who_asks_for_no_glass_gets_solid_panes(self):
        for rule in (
            r'html\[data-superficie="solido"\] \{',
            r"@media \(prefers-reduced-transparency: reduce\)",
            r"@supports not",
        ):
            with self.subTest(rule=rule):
                block = self.css[re.search(rule, self.css).start() :][:900]
                self.assertRegex(block, r"--vidrio-tinte(-barra)?: #fff;")
