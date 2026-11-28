"""UI tests of the frame of the panel (panel/base.html and panel/mas.html), round 2.

Eduardo: the menu lists exactly the sections of this delivery, in this order, and BuildAds and
ProductAds leave it (they are not part of this delivery). Lealtad, Asistente, Agenda and
Productividad are views `backend` adds (panel:lealtad, panel:asistente, panel:agenda,
panel:productividad); the phone's "Más" page lists the sections that do not fit the tab bar.
"""

import re

from django.urls import reverse

from ventas.tests.support import SalesTestCase

MENU = [
    "Inicio",
    "Pedidos",
    "Entregas",
    "Inventario",
    "Productos y precios",
    "Clientes",
    "Compras",
    "Descuentos",
    "Lealtad",
    "Asistente",
    "Agenda",
    "Productividad",
    "Ajustes",
]
# "Más" keeps its own order (Clientes stays where it was) and gains the four new sections.
MAS = [
    "Entregas",
    "Inventario",
    "Compras",
    "Descuentos",
    "Clientes",
    "Lealtad",
    "Asistente",
    "Agenda",
    "Productividad",
    "Ajustes",
]


def sidebar(html):
    return re.search(r'<aside.*?<nav aria-label="Secciones del panel".*?</nav>', html, flags=re.S)


class FrameMenuTests(SalesTestCase):
    def test_the_sidebar_lists_exactly_the_sections_of_this_delivery_in_order(self):
        nav = sidebar(self.client.get(reverse("panel:inicio")).content.decode()).group(0)

        self.assertEqual(re.findall(r"<span>([^<]+)</span>", nav), MENU)

    def test_buildads_and_productads_are_out_of_the_menu(self):
        html = self.client.get(reverse("panel:inicio")).content.decode()

        self.assertNotIn("BuildAds", html)
        self.assertNotIn("ProductAds", html)
        self.assertNotIn("ANUNCIOS", html)

    def test_the_mas_page_lists_the_sections_the_tab_bar_has_no_room_for(self):
        html = self.client.get(reverse("panel:mas")).content.decode()
        nav = re.search(r'<nav aria-label="Más secciones">.*?</nav>', html, flags=re.S).group(0)

        self.assertEqual(re.findall(r'<span class="flex-1">([^<]+)</span>', nav), MAS)

    def test_each_new_section_links_to_its_own_page(self):
        nav = sidebar(self.client.get(reverse("panel:inicio")).content.decode()).group(0)

        for name in ("lealtad", "asistente", "agenda", "productividad"):
            with self.subTest(section=name):
                self.assertIn(f'href="{reverse(f"panel:{name}")}"', nav)
