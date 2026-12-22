"""A package built in the panel, seen from the store: cards, sheet, landing, bag and comanda.

The rules of a package live in `inventory.packages` and have their own tests; here the pages are
read over HTTP, the way a customer and the cutting table see them. The package is one of the
posters of the shop: «Paquete Uno», for 10 people, $1,225.
"""

import re
from datetime import timedelta
from decimal import Decimal

from django.db import connection
from django.template.loader import render_to_string
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from inventory import packages
from inventory.models import Category, LandingPick, Product
from ventas.checkout_total import quote_order
from ventas.context_processors import bag_payload
from ventas.templatetags.escaparate import search_collections
from ventas.tests.test_checkout_total import StubGateway
from ventas.tests.test_comanda import ComandaTestCase, make_order, rows_of, text_of
from ventas.tests.test_comanda import line as order_line
from ventas.tests.test_landing import make_catalogue, make_product
from ventas.tests.test_public_cart import StoreTestCase

PHOTO = "/img/products/paquete.webp"


def make_package(category, name="Paquete Uno", price="1225.00", serves=10, lines=None, **values):
    """A saved package. Each line is (product or text, amount) or (product or text, amount,
    detail)."""
    values.setdefault("image_url", PHOTO)
    product = make_product(category, name, price, price_unit="package", **values)
    raw = []
    for what, amount, *detail in lines or [("Salsa de la casa", 1)]:
        known = isinstance(what, Product)
        raw.append(
            {
                "product": what.pk if known else None,
                "name": "" if known else what,
                "amount": str(amount),
                "unit": "kg",
                "detail": detail[0] if detail else "",
            }
        )
    packages.save_package(product, serves, packages.clean_lines(raw))
    return product


def squeezed(response):
    return re.sub(r"\s+", " ", response.content.decode())


class PackageStoreCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.categories = make_catalogue()
        cls.red = cls.categories["carnes-rojas"]
        cls.offers = Category.objects.create(name="Ofertas", slug="ofertas", order=7)
        cls.rib_eye = make_product(cls.red, "Rib Eye", "230.00")
        cls.cheese = make_product(cls.red, "Queso asadero", "90.00", price_unit="piece")
        cls.package = make_package(
            cls.offers,
            description="Para la carne asada del domingo",
            lines=[(cls.rib_eye, "1.5"), (cls.cheese, 1, "450 g"), ("Chile <güero>", "0.5")],
        )

    def get(self, name, *args, **query):
        return squeezed(self.client.get(reverse(name, args=args), query))


class BadgeTests(PackageStoreCase):
    def say(self, product=None):
        product = Product.objects.get(pk=(product or self.package).pk)
        html = render_to_string("ventas/parciales/_existencias.html", {"producto": product})
        return re.sub(r"<[^>]+>", "", html).strip(), "stock-badge--out" in html

    def count(self, stock):
        Product.objects.filter(pk=self.rib_eye.pk).update(stock=stock, track_stock=True)

    def test_a_package_nobody_counts_says_how_it_is_made_and_never_out_of_stock(self):
        self.assertEqual(self.say(), ("Se arma al pedirlo", False))

    def test_it_says_how_many_packages_its_cuts_allow(self):
        for stock, words in (
            ("5", ("Quedan 3 paquetes", False)),
            ("1.5", ("Queda 1 paquete", False)),
            ("1", ("Sin stock: sale en segundo lote", True)),
        ):
            with self.subTest(stock=stock):
                self.count(Decimal(stock))
                self.assertEqual(self.say(), words)

    def test_a_cut_out_until_notice_or_not_open_yet_speaks_for_the_package(self):
        cut = Product.objects.filter(pk=self.rib_eye.pk)
        cut.update(availability="out_until_notice")
        self.assertEqual(self.say(), ("Sin stock hasta nuevo aviso", True))

        opens = timezone.now() + timedelta(hours=1)
        cut.update(availability="available_from", available_from=opens)
        hour = timezone.localtime(opens).strftime("%H:%M")
        self.assertEqual(self.say(), (f"Disponible a partir de {hour}", True))

    def test_the_mark_on_the_package_itself_goes_first(self):
        Product.objects.filter(pk=self.package.pk).update(availability="out_until_notice")

        self.assertEqual(self.say(), ("Sin stock hasta nuevo aviso", True))

    def test_a_cut_still_answers_with_its_own_stock(self):
        self.count(Decimal("8"))

        self.assertEqual(self.say(self.rib_eye), ("Quedan 8 kg", False))


class QuoteWarningTests(PackageStoreCase):
    """A package has no stock of its own: its cuts decide if «Poco stock» is said."""

    def warnings(self, packages_wanted, product=None):
        line = {"product_id": (product or self.package).pk, "mode": "pieces"}
        quote = quote_order([{**line, "quantity": packages_wanted}], gateway=StubGateway())
        return quote.lines[0].warnings

    def test_a_package_nobody_counts_never_warns(self):
        self.assertEqual(self.warnings(50), [])

    def test_it_warns_when_its_cuts_do_not_cover_the_packages_asked(self):
        # 5 kg of Rib Eye and 1.5 kg in each package: three packages, not four.
        Product.objects.filter(pk=self.rib_eye.pk).update(stock=Decimal("5"), track_stock=True)

        self.assertEqual(self.warnings(3), [])
        self.assertEqual(self.warnings(4), ["low_stock"])

    def test_what_is_counted_by_the_piece_warns_as_before(self):
        Product.objects.filter(pk=self.cheese.pk).update(stock=Decimal("2"))

        self.assertEqual(self.warnings(2, self.cheese), [])
        self.assertEqual(self.warnings(3, self.cheese), ["low_stock"])


class CardTests(PackageStoreCase):
    def card(self, product):
        html = self.get("ventas:catalogo")
        return re.search(
            rf'<li class="[^"]*producto-card"[^>]*data-product-id="{product.pk}".*?</li>', html
        )[0]

    def test_the_card_says_the_unit_and_for_how_many_people(self):
        card = self.card(self.package)

        self.assertIn('<strong class="tw-card-shell__price">$1,225</strong>', card)
        self.assertIn('<span class="tw-card-shell__unit">/ paquete</span>', card)
        self.assertIn('<span class="tw-card-shell__price-alt">Para 10 personas</span>', card)
        self.assertNotIn("/ lb", card)

    def test_a_cut_keeps_its_price_per_pound(self):
        card = self.card(self.rib_eye)

        self.assertIn("/ lb</span>", card)
        self.assertNotIn("persona", card)

    def test_more_packages_do_not_cost_more_queries(self):
        def queries():
            with CaptureQueriesContext(connection) as captured:
                self.get("ventas:catalogo")
            return len(captured)

        queries()  # the first visit also fills what the site keeps between requests
        one = queries()
        for number in range(5):
            make_package(self.offers, f"Paquete {number}", lines=[(self.rib_eye, 1)])

        self.assertEqual(queries(), one)


class SheetTests(PackageStoreCase):
    def test_the_sheet_lists_what_the_package_brings_with_its_amounts(self):
        html = self.get("ventas:producto", self.package.pk)
        block = re.search(r'<section class="ficha__contenido .*?</section>', html)[0]

        self.assertIn("Qué trae, para 10 personas</h2>", block)
        self.assertEqual(
            re.findall(r"<li[^>]*><span>(.*?)</span><span>(.*?)</span></li>", block),
            [
                ("Rib Eye", "1.5 kg"),
                ("Queso asadero (450 g)", "1 pieza"),
                ("Chile &lt;güero&gt;", "500 g"),
            ],
        )

    def test_the_form_asks_for_packages_and_promises_no_scale(self):
        html = self.get("ventas:producto", self.package.pk)

        self.assertIn("¿Cuántos paquetes?</label>", html)
        self.assertIn("El precio es por paquete completo.", html)
        self.assertIn("$1,225.00<span", html)
        self.assertNotIn("data-etiqueta-cantidad", html)  # the script would write «piezas» there
        self.assertIn('data-cuenta="paquete"', html)  # the word the script counts with
        self.assertNotIn("lo pesa la báscula", html)

    def test_there_is_one_way_to_order_a_package_so_the_form_does_not_ask(self):
        html = self.get("ventas:producto", self.package.pk)

        self.assertNotIn("¿Cómo lo quieres?", html)
        self.assertIn('<div class="d-none"> <input type="radio" name="mode" value="pieces"', html)
        self.assertNotIn("data-piezas", html)

    def test_the_sheet_of_a_cut_does_not_change(self):
        html = self.get("ventas:producto", self.rib_eye.pk)

        self.assertNotIn("ficha__contenido", html)
        self.assertIn("¿Cómo lo quieres?", html)
        self.assertIn("data-etiqueta-cantidad>Cantidad</label>", html)
        self.assertIn('data-cuenta="pieza"', html)
        self.assertIn("lo pesa la báscula", html)

    def test_a_package_without_people_does_not_invent_them(self):
        plain = make_package(self.offers, "Paquete Mini", serves=None)

        self.assertIn("Qué trae</h2>", self.get("ventas:producto", plain.pk))


class LandingTests(PackageStoreCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.cuts = [make_product(cls.red, f"Corte {n}", f"{900 - n}.00") for n in range(8)]

    def slides(self):
        return re.findall(r'class="showcase__slide-title">(.*?)</h3>', self.get("ventas:landing"))

    def cards(self, heading):
        html = self.get("ventas:landing")
        if f'id="{heading}"' not in html:
            return None
        block = html.split(f'id="{heading}"', 1)[1].split("</section>", 1)[0]
        return re.findall(r'class="showcase-card__name">(.*?)</h3>', block)

    def test_without_picks_the_landing_is_the_one_of_always(self):
        self.assertEqual(self.slides(), ["Corte 0", "Corte 1", "Corte 2"])
        self.assertEqual(self.cards("showcase-title"), [f"Corte {n}" for n in range(3, 7)])
        self.assertIsNone(self.cards("nuevo-titulo"))
        self.assertNotIn("Lo nuevo", self.get("ventas:landing"))

    def test_what_the_admin_picks_goes_first_and_the_rest_is_filled(self):
        packages.save_picks(self.package, ["carousel"])
        packages.save_picks(self.cuts[7], ["popular"])

        self.assertEqual(self.slides(), ["Paquete Uno", "Corte 0", "Corte 1"])
        self.assertEqual(self.cards("showcase-title"), ["Corte 7", "Corte 2", "Corte 3", "Corte 4"])

    def test_a_pick_of_one_section_never_fills_a_place_of_another(self):
        packages.save_picks(self.cuts[0], ["new"])

        self.assertEqual(self.slides(), ["Corte 1", "Corte 2", "Corte 3"])
        self.assertEqual(self.cards("nuevo-titulo"), ["Corte 0"])

    def test_the_admin_may_show_a_product_in_every_section(self):
        packages.save_picks(self.package, LandingPick.Section.values)

        self.assertEqual(self.slides()[0], "Paquete Uno")
        self.assertEqual(self.cards("showcase-title")[0], "Paquete Uno")
        self.assertEqual(self.cards("nuevo-titulo"), ["Paquete Uno"])

    def test_a_full_carousel_shows_only_the_picks(self):
        for cut in self.cuts[5:8]:
            packages.save_picks(cut, ["carousel"])

        self.assertEqual(self.slides(), ["Corte 5", "Corte 6", "Corte 7"])
        self.assertEqual(self.cards("showcase-title"), [f"Corte {n}" for n in range(4)])

    def test_a_pick_off_the_catalogue_or_without_photo_leaves_its_place(self):
        packages.save_picks(self.cuts[6], ["new"])
        packages.save_picks(self.package, ["new"])
        Product.objects.filter(pk=self.cuts[6].pk).update(is_active=False)
        self.assertEqual(self.cards("nuevo-titulo"), ["Paquete Uno"])

        Product.objects.filter(pk=self.package.pk).update(image_url="")
        self.assertIsNone(self.cards("nuevo-titulo"))

    def test_a_package_says_its_unit_its_people_and_what_to_do(self):
        packages.save_picks(self.package, ["carousel", "new"])

        html = self.get("ventas:landing")

        self.assertIn(
            '$1,225.00<span class="showcase__slide-unit">/ paquete para 10 personas</span>', html
        )
        self.assertIn("Ver qué trae <span", html)
        self.assertIn(
            '$1,225.00<span class="showcase-card__unit"> / paquete para 10 personas</span>', html
        )

    def test_the_offers_write_the_price_like_the_rest_of_the_page(self):
        html = self.get("ventas:landing")

        self.assertIn('class="landing-offer__price">$1,225.00<span', html)

    def test_a_package_never_takes_a_place_by_its_price(self):
        """The dearest of all, in a category of cuts: only the admin puts it on the landing."""
        make_package(self.red, "Paquete Cinco", "4845.00")

        self.assertNotIn("Paquete Cinco", self.slides())


class SearchCollectionTests(PackageStoreCase):
    def packages_listed(self):
        return [product.name for product in dict(search_collections())["Paquetes para parrilla"]]

    def test_the_packages_of_the_panel_are_listed_although_they_have_no_stock(self):
        make_package(self.offers, "Paquete Mini", "930.00")
        make_product(self.red, "Chistorra", "85.00", price_unit="package", stock=Decimal("9"))

        self.assertEqual(self.packages_listed(), ["Paquete Mini", "Paquete Uno"])

    def test_until_there_is_one_it_lists_what_is_sold_by_package(self):
        self.package.delete()
        make_product(self.red, "Chistorra", "85.00", price_unit="package", stock=Decimal("9"))
        make_product(self.red, "Sin existencias", "85.00", price_unit="package")

        self.assertEqual(self.packages_listed(), ["Chistorra"])


class BagTests(StoreTestCase):
    def setUp(self):
        super().setUp()
        self.package = make_package(self.store["bistec"].category)
        self.gateway.products[self.package.pk] = dict(
            self.gateway.products[self.store["camiseta"].pk], price=Decimal("1225.00")
        )

    def add_package(self, amount):
        url = reverse("ventas:tienda_agregar", args=[self.package.pk])
        return self.client.post(url, {"mode": "pieces", "amount": amount})

    def test_the_bag_and_the_cart_count_packages_not_pieces(self):
        for amount, words in (("1", "1 paquete"), ("2", "2 paquetes")):
            with self.subTest(amount=amount):
                self.client.cookies.clear()
                self.add_package(amount)
                response = self.client.get(reverse("ventas:carrito"))

                [line] = bag_payload(response.wsgi_request)["lineas"]
                self.assertEqual(line["cantidad"], words)
                page = squeezed(response)
                self.assertRegex(page, rf"{words}\s*</p>")
                self.assertNotIn("Por piezas:", page)

    def test_a_product_by_the_piece_keeps_its_words(self):
        self.add("camiseta", mode="pieces", amount="2")
        response = self.client.get(reverse("ventas:carrito"))

        [line] = bag_payload(response.wsgi_request)["lineas"]
        self.assertEqual(line["cantidad"], "2 piezas")
        self.assertIn("Por piezas: 2", squeezed(response))


class OrderContentsTests(ComandaTestCase):
    """What the cutting table reads: the copy of the order, for all the packages of the line."""

    def setUp(self):
        super().setUp()
        package = order_line("Paquete Uno", "0.000", mode="pieces", pieces=2, note="Sin grasa")
        package["components"] = [
            {"product_id": 1, "name": "Rib Eye", "amount": "1.500", "unit": "kg"},
            {
                "product_id": 2,
                "name": "Queso",
                "amount": "1.000",
                "unit": "piece",
                "detail": "450 g",
            },
            {"product_id": None, "name": "Chile <güero>", "amount": "0.250", "unit": "kg"},
        ]
        self.order = make_order([package, order_line("Bistec", "0.500")])

    def test_the_comanda_says_what_to_cut_for_all_the_packages(self):
        response = self.page_of(self.order)
        html = response.content.decode()
        (package_css, package), (inside_css, inside), (steak_css, steak) = rows_of(html)

        self.assertEqual(package[1:], ["Paquete Uno", "2 paquetes", "Sin grasa"])
        self.assertEqual(
            inside, ["", "3 kg Rib Eye 2 piezas Queso (450 g) 500 g Chile &lt;güero&gt;"]
        )
        self.assertEqual(steak[1:3], ["Bistec", "500 g"])
        self.assertEqual(html.count('class="trae"'), 1)
        # What it brings has a row of its own as wide as the sheet, with the shade of its package.
        self.assertIn('<td colspan="3"><ul class="trae" aria-label="Qué lleva Paquete Uno">', html)
        self.assertEqual(package_css, ["renglon", "renglon--paquete"])
        self.assertEqual(inside_css, ["renglon", "renglon--trae"])
        self.assertEqual(steak_css, ["renglon", "renglon--sombreada"])

    def test_the_order_page_says_it_too_and_prices_each_package(self):
        html = self.client.get(
            reverse("ventas:pedido_detalle", args=[self.order.pk])
        ).content.decode()
        text = text_of(html)

        self.assertIn("2 paquetes · $180.00 cada uno 3 kg Rib Eye 2 piezas Queso (450 g)", text)
        self.assertIn("0.500 kg · $180.00 el kilo", text)

    def test_the_ticket_of_the_board_counts_packages(self):
        html = text_of(self.client.get(reverse("orders:board")).content.decode())

        self.assertIn("2 paquetes · $180.00", html)
        self.assertNotIn("2 pz", html)

    def test_the_counter_offers_it_by_the_package(self):
        category = Category.objects.create(name="Paquetes", slug="paquetes-mostrador")
        make_package(category, name="Paquete Mostrador")

        html = self.client.get(reverse("ventas:nueva"), {"q": "Paquete Mostrador"}).content.decode()

        self.assertIn("Por paquete", html)
        self.assertNotIn("Por piezas", html)
