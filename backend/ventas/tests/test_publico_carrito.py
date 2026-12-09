"""Round 3: the cart page (`ventas/tienda/_carrito.html`) must not lose its content.

"Una prueba de que `_carrito.html` no pierde su contenido." The partial is painted by /carrito/
inside the store frame; the header around it (`#cartBtn`, the counter) and the drawer (`#bolsa`)
are the shared partials of `parciales/`. This pins what each piece must keep: if a refactor drops
a line, a form, the total or the way on, one of these fails and names it.
"""

import re

from django.urls import reverse

from ventas.tests import test_public_cart as base


def squeeze(html):
    return re.sub(r"\s+", " ", html)


class CartPartialContentTests(base.StoreTestCase):
    def full_page(self):
        self.add("bistec", mode="weight", amount="2", unit="kg", note="Sin grasa")
        self.add("camiseta", mode="pieces", amount="2")
        return squeeze(self.page().content.decode())

    def test_the_page_declares_the_shop_icon_like_the_other_store_pages(self):
        html = self.full_page()

        self.assertIn(
            '<link rel="icon" href="/img/recursos_web/logo-user.webp" type="image/webp"', html
        )

    def test_the_section_keeps_its_title_and_the_two_steps(self):
        html = self.full_page()

        self.assertIn('<section id="carrito" aria-labelledby="carrito-title"', html)
        self.assertRegex(html, r'<h1 id="carrito-title"[^>]*>Tu carrito</h1>')
        self.assertIn('aria-label="Pasos de la compra"', html)
        self.assertRegex(html, r'<li aria-current="step"[^>]*>1 · Carrito</li>')
        self.assertIn("2 · Resumen y pago", html)

    def test_each_line_keeps_its_name_amount_price_note_and_its_two_forms(self):
        html = self.full_page()
        lines = re.findall(r"<li class=\"grid grid-cols-\[5rem.*?</li>", html)

        self.assertEqual(len(lines), 2)
        bistec, camiseta = lines
        self.assertIn(reverse("ventas:producto", args=[self.store["bistec"].pk]), bistec)
        self.assertIn("Bistec", bistec)
        self.assertIn("Por peso: 2 kg", bistec)
        self.assertIn("$400.00 MXN", bistec)
        self.assertIn("Observaciones: “Sin grasa”", bistec)
        self.assertIn("Por piezas: 2", camiseta)
        for line, key in ((bistec, "bistec"), (camiseta, "camiseta")):
            pk = self.store[key].pk
            self.assertIn(f'action="{reverse("ventas:tienda_actualizar", args=[pk])}"', line)
            self.assertIn(f'action="{reverse("ventas:tienda_quitar", args=[pk])}"', line)
            self.assertEqual(line.count('name="csrfmiddlewaretoken"'), 2)
            self.assertIn("Cambiar cantidad", line)
            self.assertIn("Quitar del carrito", line)
            self.assertRegex(line, r'<input type="number" name="amount"')

    def test_the_aside_keeps_the_total_the_currency_form_and_the_way_on(self):
        html = self.full_page()
        aside = html[html.index('<aside aria-labelledby="resumen-titulo"') :]
        aside = aside[: aside.index("</aside>")]

        self.assertIn("$900.00", aside)
        self.assertIn("data-currency-form", aside)
        self.assertRegex(aside, r'<select name="currency"')
        self.assertIn(f'href="{reverse("ventas:carrito_resumen")}?currency=MXN"', aside)
        self.assertIn("Continuar al resumen", aside)

    def test_the_header_keeps_the_cart_button_with_its_counter_and_no_drawer(self):
        html = self.full_page()

        self.assertRegex(html, r'<a [^>]*href="/carrito/"[^>]*id="cartBtn" aria-label="Carrito">')
        self.assertRegex(html, r'id="cartBtn"[^>]*>.*?<span data-cart-count [^>]*>\s*2\s*</span>')
        # The cart page is the cart: the button points at no drawer and none is painted here.
        self.assertNotIn('id="bolsa"', html)
        self.assertNotIn('aria-controls="bolsa"', html)

    def test_the_drawer_of_the_other_pages_keeps_the_same_contract(self):
        self.add("bistec")
        html = squeeze(self.page("ventas:catalogo").content.decode())

        self.assertRegex(html, r'id="cartBtn" aria-label="Carrito" aria-controls="bolsa"')
        self.assertRegex(html, r'<dialog class="bolsa" id="bolsa" aria-labelledby="bolsa-titulo"')
        self.assertRegex(html, r"data-cart-count [^>]*>\s*1\s*<")

    def test_an_empty_cart_keeps_its_message_and_the_way_back_and_paints_no_total(self):
        html = squeeze(self.page().content.decode())

        self.assertIn("Tu carrito está vacío.", html)
        self.assertIn(f'href="{reverse("ventas:catalogo")}"', html)
        self.assertIn("Ver los productos", html)
        self.assertNotIn('aria-labelledby="resumen-titulo"', html)
        self.assertNotIn("data-cart-count", html)
