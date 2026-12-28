"""Tests of the one header of the store on the pages of the old store frame (S19.3, S19.4).

Eduardo asked for the same header on every public page (2026-11-18, again in L34). The landing,
the products page and the sign-in page are covered in test_acceso_page.py (SharedHeaderTests);
this file covers the pages that extend `ventas/tienda/base.html` (the cart and the privacy
notice), which now paint the same partials: `parciales/_cabecera.html`, `_buscar.html` and
`_pie.html`. Left: menu and search. Centre: the wordmark. Right: Contacto, the account and the
cart. Each panel is a native popover opened by `popovertarget`, so it opens without JavaScript.
The cart drawer lives on the products page; here the cart button is a link to the cart page.
"""

import json
import re
from decimal import Decimal
from unittest import mock

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from inventory.models import Product
from ventas.negocio import NEGOCIO
from ventas.tests.support import FakeGateway, make_store

# The pages that extend ventas/tienda/base.html and need no order in the session.
PAGES = ("ventas:carrito", "ventas:privacidad")
DEFAULT_PAGE = "ventas:carrito"
PANELS = ("site-menu", "site-search", "site-contact")


def header_of(html):
    start = html.index("<header")
    return html[start : html.index("</header>", start)]


class HeaderTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.store = make_store()

    def setUp(self):
        ids = {key: self.store[key].pk for key in ("bistec", "molida", "camiseta")}
        patcher = mock.patch(
            "ventas.services.get_gateway", return_value=FakeGateway.from_cases(ids)
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        cache.clear()
        self.addCleanup(cache.clear)

    def page(self, name=DEFAULT_PAGE):
        return self.client.get(reverse(name)).content.decode()


class SameHeaderTests(HeaderTestCase):
    def test_each_page_in_pages_paints_the_shared_partials_and_not_the_old_ones(self):
        for name in PAGES:
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                for partial in ("_cabecera", "_iconos", "_buscar", "_pie"):
                    self.assertTemplateUsed(response, f"ventas/parciales/{partial}.html")
                for old in ("_cabecera", "_paneles", "_pie"):
                    self.assertTemplateNotUsed(response, f"ventas/tienda/{old}.html")

    def test_each_page_in_pages_has_the_same_header_as_the_sign_in_page(self):
        reference = re.sub(r"\s+", " ", header_of(self.page("ventas:acceso")))
        for name in PAGES:
            header = header_of(self.page(name))
            with self.subTest(page=name):
                targets = re.findall(r'popovertarget="([a-z-]+)"', header)
                self.assertEqual(targets, ["site-menu", "site-search", "site-contact"])
                self.assertIn('href="/acceso/"', header)
                self.assertIn(">Menú<", header)
                self.assertIn(">Contacto<", header)
                self.assertEqual(re.sub(r"\s+", " ", header), reference)

    def test_every_panel_exists_once_with_a_label_and_a_close_button(self):
        html = self.page()
        for panel in PANELS:
            with self.subTest(panel=panel):
                self.assertEqual(html.count(f'id="{panel}"'), 1)
                tag = re.search(rf'<[a-z]+ [^>]*id="{panel}"[^>]*>', html).group(0)
                self.assertRegex(tag, r"\bpopover\b")
                self.assertRegex(tag, r'aria-label(ledby)?="')
                self.assertRegex(html, rf'popovertarget="{panel}" popovertargetaction="hide"')

    def test_the_cart_button_is_a_link_to_the_cart_page_and_points_at_no_drawer(self):
        header = header_of(self.page())

        self.assertRegex(header, r'href="/carrito/" id="cartBtn" aria-label="Carrito">')
        self.assertNotIn('id="bolsa"', self.page())

    def test_the_title_sits_in_the_centre_and_goes_home(self):
        header = header_of(self.page())

        self.assertRegex(
            header, r'site-header__zone--center">\s*<a class="site-header__wordmark" href="/"'
        )

    def test_the_header_is_solid_on_the_pages_that_have_no_video(self):
        for name in PAGES:
            with self.subTest(page=name):
                html = self.page(name)
                self.assertRegex(html, r'<header class="main-header site-header" id="mainHeader"')
                self.assertNotIn("main-header--over-media", html)


class PanelsTests(HeaderTestCase):
    def test_the_menu_links_the_pages_and_the_active_categories(self):
        html = self.page()
        menu = html[html.index('id="site-menu"') : html.index('id="site-contact"')]

        for href in ("/", "/productos/", "/acceso/", "/#preguntas", "/privacidad/"):
            with self.subTest(href=href):
                self.assertIn(f'href="{href}"', menu)
        self.assertIn(f'href="/productos/?category={self.store["meat"].pk}"', menu)
        self.assertIn(">Res<", menu)

    def test_the_search_is_a_get_form_to_the_catalogue(self):
        html = self.page()
        search = html[html.index('id="site-search"') :]

        self.assertRegex(search, r'<form [^>]*action="/productos/" method="get"')
        self.assertRegex(search, r'<input [^>]*type="search" name="q"')

    def test_the_contact_panel_carries_only_what_the_owner_listed(self):
        # The owner's list (Engram #3421): phone, e-mail, WhatsApp, «Contáctanos» to the landing's
        # contact section, and the FAQ. Address and hours live in that section, not in the panel.
        html = self.page()
        panel = html[html.index('id="site-contact"') :]
        panel = panel[: panel.index("</ul>")]

        self.assertIn(NEGOCIO["telefono_href"], panel)
        self.assertIn('href="mailto:', panel)
        self.assertIn(NEGOCIO["whatsapp_href"], panel)
        self.assertRegex(panel, r'href="/?#contacto"')
        self.assertRegex(panel, r'href="/?#preguntas"')
        self.assertNotIn(NEGOCIO["direccion"][0], panel)
        self.assertNotIn("Lunes a sábado", panel)

    def test_the_footer_keeps_its_contact_section(self):
        for name in PAGES:
            with self.subTest(page=name):
                html = self.page(name)
                footer = html[html.index("<footer") :]
                self.assertIn(NEGOCIO["telefono_href"], footer)
                self.assertIn('href="/privacidad/"', footer)


class CartPanelTests(HeaderTestCase):
    def add(self, key, **fields):
        data = {"mode": "weight", "amount": "0.5", "unit": "kg"}
        data.update(fields)
        self.client.post(reverse("ventas:tienda_agregar", args=[self.store[key].pk]), data)

    def bolsa(self, name="ventas:catalogo"):
        # The drawer lives on the products page; the other pages link to the cart page.
        html = self.page(name)
        panel = html[html.index('id="bolsa"') :]
        return panel[: panel.index("</dialog>")]

    def test_an_empty_cart_says_so(self):
        self.assertIn("Tu carrito está vacío.", self.bolsa())

    def test_it_lists_each_line_with_its_amount_and_note_and_no_price(self):
        self.add("bistec", note="Sin tanta grasa")
        self.add("molida", mode="money", amount="150", unit="")

        panel = self.bolsa()

        self.assertIn("Bistec", panel)
        self.assertIn("0.5 kg", panel)
        self.assertIn("Sin tanta grasa", panel)
        self.assertIn("Molida", panel)
        self.assertIn("$150", panel)
        self.assertNotIn("$100", panel)  # the quote of the bistec is not shown here
        self.assertIn('href="/carrito/"', panel)

    def test_each_line_can_be_removed_with_a_post_form(self):
        self.add("bistec")

        panel = self.bolsa()

        action = reverse("ventas:tienda_quitar", args=[self.store["bistec"].pk])
        self.assertRegex(panel, rf'<form method="post" action="{action}"')
        self.assertIn("csrfmiddlewaretoken", panel)

    def test_the_counter_in_the_header_counts_the_lines(self):
        self.add("bistec")
        self.add("molida")

        self.assertRegex(header_of(self.page()), r"data-cart-count[^>]*>2<")

    def test_a_product_that_left_the_catalogue_is_not_listed(self):
        self.add("bistec")
        Product.objects.filter(pk=self.store["bistec"].pk).update(is_active=False)

        self.assertNotIn("Bistec", self.bolsa())


class SearchJsonTests(HeaderTestCase):
    def search(self, q):
        return self.client.get(reverse("ventas:buscar"), {"q": q})

    def test_it_returns_the_matching_active_products_with_their_page(self):
        data = json.loads(self.search("bis").content)

        self.assertEqual(len(data["resultados"]), 1)
        result = data["resultados"][0]
        self.assertEqual(result["nombre"], "Bistec")
        self.assertEqual(result["url"], reverse("ventas:producto", args=[self.store["bistec"].pk]))
        self.assertEqual(result["precio"], "200.00")
        self.assertEqual(result["unidad"], "kg")
        self.assertNotIn("cost", json.dumps(data))

    def test_a_query_shorter_than_two_letters_returns_nothing(self):
        self.assertEqual(json.loads(self.search("b").content), {"resultados": []})

    def test_it_never_returns_more_than_eight(self):
        meat = self.store["meat"]
        for n in range(12):
            Product.objects.create(category=meat, name=f"Corte {n}", price_per_kg=Decimal("1"))

        self.assertEqual(len(json.loads(self.search("corte").content)["resultados"]), 8)

    def test_only_a_read_is_allowed(self):
        self.assertEqual(self.client.post(reverse("ventas:buscar")).status_code, 405)

    def test_the_answer_may_only_be_kept_by_the_browser_for_a_moment(self):
        cache_control = self.search("bis")["Cache-Control"]

        self.assertIn("private", cache_control)
        self.assertIn("max-age=30", cache_control)


class HeaderScriptTests(HeaderTestCase):
    def test_each_page_in_pages_loads_the_shell_of_the_build_and_not_the_old_script(self):
        for name in PAGES:
            with self.subTest(page=name):
                html = self.page(name)
                shell = r'<script type="module" src="/static/vite/assets/shell-[\w-]+\.js"'
                self.assertRegex(html, shell)
                self.assertNotIn("/static/tienda/tienda.js", html)
                self.assertRegex(html, r"<body [^>]*data-boutique")
                self.assertIn('<div class="boutique-scene" aria-hidden="true">', html)
                self.assertNotIn("data-embers", html)
