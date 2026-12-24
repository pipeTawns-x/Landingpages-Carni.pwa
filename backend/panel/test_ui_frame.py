"""UI tests of the frame of the panel (panel/base.html and panel/mas.html).

BuildAds and ProductAds are in both menus as pages under development («falta la vista de buildads y
productsads»), without a group of their own («tenemos BuildAds y ProductAds, nada más»). The "Más"
page of the phone lists the sections that do not fit the tab bar. The whole menu, in its order, is
in test_marco.
"""

import re

from django.urls import reverse

from ventas.tests.support import SalesTestCase


def sidebar(html):
    return re.search(r'<aside.*?<nav aria-label="Secciones del panel".*?</nav>', html, flags=re.S)


class FrameMenuTests(SalesTestCase):
    def test_buildads_and_productads_are_in_both_menus_without_a_group_of_their_own(self):
        side = sidebar(self.client.get(reverse("panel:inicio")).content.decode()).group(0)
        phone = self.client.get(reverse("panel:mas")).content.decode()

        for name in ("buildads", "productads"):
            with self.subTest(section=name):
                self.assertEqual(side.count(f'href="{reverse(f"panel:{name}")}"'), 1)
                self.assertIn(f'href="{reverse(f"panel:{name}")}"', phone.split("Más secciones")[1])
        self.assertNotIn("Publicidad", side)


class FrameTitleAndMergedNavigationTests(SalesTestCase):
    """Round 2: the shop's full name, and «Productos y precios» merged into «Inventario»."""

    def html(self, name="panel:inicio"):
        return self.client.get(reverse(name)).content.decode()

    def test_the_phone_says_the_section_on_top_and_the_full_name_in_mas(self):
        """«Los títulos, abrévialos» (Eduardo, 2026-12-22): the bar has room for one title."""
        header = re.search(r"<header.*?</header>", self.html(), re.S).group(0)
        self.assertRegex(header, r"(?s)<h1[^>]*>\s*Inicio\s*</h1>")

        main = re.search(r"<main.*?</main>", self.html("panel:mas"), re.S).group(0)
        self.assertIn("Carnicería El Señor de La Misericordia", main)

    def test_productos_y_precios_is_gone_from_both_navigations(self):
        # Only the frame: a page may still mention the name in its own content (Inicio does).
        html = self.html()
        aside = re.search(r"<aside.*?</aside>", html, re.S).group(0)
        tabs = re.search(r"<nav [^>]*lg:hidden.*?</nav>", html, re.S).group(0)

        for fragment in (aside, tabs):
            self.assertNotIn("Productos y precios", fragment)
            self.assertNotIn('href="/panel/productos/"', fragment)

    def test_the_tab_bar_inventory_tab_goes_to_the_merged_page_and_says_inventario(self):
        tabs = re.search(r"<nav [^>]*lg:hidden.*?</nav>", self.html(), re.S).group(0)

        self.assertIn('href="/panel/inventario/"', tabs)
        self.assertIn("<span>Inventario</span>", tabs)
        self.assertNotIn("<span>Productos</span>", tabs)
