"""Tests of the store's landing page (`ventas:landing`, /): the real index.html, painted by Django.

The page keeps the design, the texts and the sections of index.html (header, hero video, the
nine category tiles, the showcase, the reviews, about, contact and footer). The categories and the
showcase come from the real catalogue (active rows only, never the cost); the scripts and the
styles come from the Vite build (`{% vite_asset %}`), so the CSP that only admits 'self' holds.
What the parallel store invented (its frame, its family section, its FAQ) is not on the page.
"""

import json
import re
from datetime import timedelta
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from inventory.models import Category, Product, Promotion
from ventas import cart
from ventas.negocio import HORARIO, NEGOCIO

COST = "123.45"
HIDDEN_NAME = "De categoria oculta"


def make_catalogue():
    """The categories of the real store (slug and order as in supabase/seed.sql) and some cuts."""
    slugs = (
        ("carnes-rojas", "Carnes Rojas", "/img/products/res.webp"),
        ("cortes-especiales", "Cortes Especiales", "/img/products/premium.webp"),
        ("cerdo", "Cerdo", "/img/products/cerdo.webp"),
        ("pollo", "Pollo", "/img/products/pollo.webp"),
        ("merch", "Merch", "/img/products/merch.webp"),
    )
    categories = {
        slug: Category.objects.create(name=name, slug=slug, order=order, image_url=image)
        for order, (slug, name, image) in enumerate(slugs, start=1)
    }
    categories["oculta"] = Category.objects.create(
        name="Oculta", slug="oculta", order=99, is_active=False
    )
    return categories


def make_product(category, name, price, **extra):
    extra.setdefault("image_url", f"/img/products/{name.lower()}.webp")
    return Product.objects.create(
        category=category, name=name, price_per_kg=Decimal(price), **extra
    )


class LandingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.categories = make_catalogue()
        red, special = cls.categories["carnes-rojas"], cls.categories["cortes-especiales"]
        make_product(red, "Bistec", "200.00", description="Para la parrilla")
        make_product(red, "Molida", "140.00")
        make_product(special, "Ribeye", "549.00", metadata={"cost_per_kg": COST, "costo": COST})
        make_product(cls.categories["merch"], "Camiseta", "250.00", price_unit="piece")
        make_product(red, "Descontinuado", "999.00", is_active=False)
        make_product(cls.categories["oculta"], HIDDEN_NAME, "888.00")

    def setUp(self):
        self.url = reverse("ventas:landing")

    def html(self):
        return re.sub(r"\s+", " ", self.client.get(self.url).content.decode())

    def test_it_lives_at_the_root(self):
        self.assertEqual(self.url, "/")

    def test_the_header_wordmark_is_text_and_the_avatar_keeps_the_light_webp(self):
        # The header carries the rebranding wordmark as typeset text (owner's decision, Engram
        # #3411): «CARNICERÍA» in white spaced capitals over «EL SEÑOR DE LA MISERICORDIA» in gold
        # between two rules. The image stays only as the assistant's avatar.
        # logo-user.png is an opaque 1254x363 wordmark of 699 KB, not a square: the three tags
        # said 512x512 (a wrong box that jumps when the image loads) and the favicon link made
        # the browser download the PNG as well. The WebP is the same picture at 428x124.
        html = self.html()
        webp = Path(settings.BASE_DIR).parent / "public/img/recursos_web/logo-user.webp"

        self.assertLess(webp.stat().st_size, 40 * 1024)
        self.assertIn('<span class="site-wordmark__name">CARNICERÍA</span>', html)
        self.assertIn("EL SEÑOR DE LA MISERICORDIA", html)
        # Only the assistant's avatar uses the image now (the menu no longer repeats the logo).
        self.assertEqual(html.count('src="/img/recursos_web/logo-user.webp"'), 1)
        self.assertEqual(html.count('width="428" height="124"'), 1)
        self.assertNotIn('src="/img/recursos_web/logo-user.png"', html)
        self.assertNotIn('rel="icon" href="/img/recursos_web/logo-user.png"', html)
        # Social crawlers do not always read WebP, and og:image is not a page load.
        self.assertIn('content="/img/recursos_web/logo-user.png"', html)

    def test_an_anonymous_visitor_gets_the_real_index_and_not_the_parallel_store_frame(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "ventas/index.html")
        self.assertTemplateNotUsed(response, "ventas/tienda/base.html")
        self.assertContains(
            response,
            "<title>Cortes Premium a Tu Puerta | Carnicería El Señor de La Misericordia - SLP"
            "</title>",
        )

    def test_it_keeps_the_sections_and_the_texts_of_the_real_index(self):
        html = self.html()

        for text in (
            "Nuestras Categorías",
            "De la vitrina",
            "Lo que se lleva la gente",
            "Sobre Nosotros",
            "Quiénes Somos",
            "Horario de Atención",
            HORARIO["dias"],
            f"{HORARIO['abre']} - {HORARIO['cierra']}",
            HORARIO["cerrado"],
            "Contacto Directo",
            "+52 444 271 5470",
            "Agua Marina 110",
            "Cómo llegar",
            "Club Misericordia",
        ):
            with self.subTest(text=text):
                self.assertIn(text, html)
        for identifier in (
            "mainHeader",
            "menuToggle",
            "searchBtn",
            "cartBtn",
            "site-menu",
            "site-contact",
            "site-search",
            "preguntas",
            "categoriesReactRoot",
            "showcaseReactRoot",
            "resenasReactRoot",
            "sobre-nosotros",
            "contacto",
            "chatPanel",
        ):
            with self.subTest(identifier=identifier):
                self.assertIn(f'id="{identifier}"', html)

    def test_it_leaves_out_what_the_parallel_store_invented(self):
        html = self.html()

        self.assertNotIn("Carnicería de familia, pieza por pieza", html)
        self.assertNotIn("/static/tienda/", html)

    def test_the_faq_the_other_pages_link_to_is_here_with_native_details(self):
        html = self.html()

        self.assertIn('id="preguntas"', html)
        self.assertIn("Preguntas frecuentes", html)
        self.assertEqual(len(re.findall(r"<details[ >]", html)), 3)
        self.assertIn("¿Cuál es el pedido mínimo?", html)
        self.assertIn("Para entrega a domicilio, $150.", html)
        # Only what the store really does: there is no coverage check in the order form.
        self.assertIn("Escríbenos o llámanos con tu colonia", html)
        self.assertNotIn("te decimos si tu colonia está cubierta", html)
        self.assertIn('href="/#preguntas"', html)

    def test_the_footer_links_the_privacy_notice(self):
        self.assertIn('href="/privacidad/"', self.html())

    def test_the_header_floats_over_the_film_until_the_script_turns_it_solid(self):
        self.assertRegex(
            self.html(), r'<header class="main-header site-header main-header--over-media"'
        )

    def test_the_header_and_the_footer_link_to_the_pages_of_the_store(self):
        html = self.html()

        self.assertRegex(html, r'<a class="site-header__wordmark" href="/"')
        self.assertIn('href="/acceso/"', html)
        self.assertIn('href="/productos/"', html)
        self.assertNotRegex(html, r'(?:href|src)="(?:index|products|accessweb)\.html')
        for href in (NEGOCIO["facebook"], NEGOCIO["instagram"], NEGOCIO["whatsapp_href"]):
            self.assertIn(f'href="{href}"', html)
        self.assertIn(NEGOCIO["mapa_href"].replace("&", "&amp;"), html)

    def test_each_active_category_is_a_tile_with_its_icon_text_and_link(self):
        html = self.html()
        red = self.categories["carnes-rojas"]

        self.assertEqual(html.count('class="category-card category-card-'), 5)
        self.assertIn(f'href="/productos/?category={red.pk}"', html)
        self.assertIn("Selección premium para parrilla y asados", html)
        # Line icons of the one sprite (parciales/_iconos.html), never Bootstrap Icons.
        self.assertIn('<use href="#i-flame"></use>', html)
        self.assertIn('<symbol id="i-flame"', html)
        self.assertNotIn("bi bi-", html.split('id="categoriesReactRoot"')[1].split("</section>")[0])
        self.assertIn("Ver Productos", html)
        self.assertIn('src="/img/products/res.webp"', html)
        self.assertNotIn(f"category={self.categories['oculta'].pk}", html)
        self.assertNotIn(">Oculta<", html)

    def test_the_tiles_take_their_slot_from_the_order_of_the_category(self):
        html = self.html()

        for order in range(1, 6):
            with self.subTest(order=order):
                self.assertIn(f'class="category-card category-card-{order} is-visible"', html)

    def test_the_tiles_are_visible_without_any_script(self):
        # The stylesheet hides a tile until `is-visible` is set (the old island set it on scroll).
        # The page is complete before a script runs, so Django writes it.
        html = self.html()

        self.assertEqual(
            html.count('class="category-card category-card-'), html.count(' is-visible"')
        )

    def test_a_category_without_a_known_description_still_shows(self):
        nueva = Category.objects.create(name="Mariscos", slug="mariscos", order=10)

        html = self.html()

        self.assertIn(f'href="/productos/?category={nueva.pk}"', html)
        self.assertIn("Productos de la carnicería", html)

    def test_a_category_picture_that_is_not_an_address_falls_back_to_the_default(self):
        Category.objects.filter(slug="pollo").update(image_url="javascript:alert(1)")

        html = self.html()

        self.assertNotIn("javascript:", html)
        self.assertIn('src="/img/products/otrosproductos.webp"', html)

    def test_the_showcase_is_a_carousel_and_cards_of_cuts_sold_by_weight(self):
        for number in range(7):
            make_product(self.categories["pollo"], f"Pieza {number}", f"{50 + number}.00")

        html = self.html()

        self.assertIn('id="showcaseCarousel"', html)
        self.assertIn('data-bs-ride="carousel"', html)
        self.assertRegex(html, r"carousel-item active")
        for name in ("Ribeye", "Bistec", "Molida"):
            with self.subTest(name=name):
                self.assertIn(f'class="showcase__slide-title">{name}</h3>', html)
        self.assertIn("Para la parrilla", html)
        card = Product.objects.get(name="Pieza 6")
        self.assertIn(f'<a class="showcase-card__link" href="/productos/{card.pk}/">', html)
        # The fourth dearest cut is the first card, with its price per kilo.
        self.assertIn('class="showcase-card__name">Pieza 6</h3>', html)
        self.assertIn(
            '<p class="showcase-card__price">$56.00<span class="showcase-card__unit"> / kg</span>',
            html,
        )

    def test_the_rotating_showcase_has_a_pause_button_that_only_the_script_shows(self):
        html = self.html()

        self.assertRegex(
            html, r'<button type="button" class="showcase__pause" data-showcase-pause[^>]* hidden>'
        )
        self.assertIn("Pausar carrusel", html)

    def test_the_showcase_leads_with_the_most_expensive_cut_and_skips_what_is_not_by_weight(self):
        html = self.html()

        self.assertLess(html.index("Ribeye"), html.index("Bistec"))
        self.assertLess(html.index("Bistec"), html.index("Molida"))
        self.assertNotIn("Camiseta", html)

    def test_the_showcase_holds_three_slides_and_four_cards_at_most(self):
        red = self.categories["carnes-rojas"]
        for number in range(12):
            make_product(red, f"Extra {number:02d}", f"{10 + number}.00")

        html = self.html()

        self.assertEqual(html.count('class="carousel-item'), 3)
        self.assertEqual(html.count('class="showcase-card"'), 4)

    def test_without_products_the_showcase_does_not_open_an_empty_carousel(self):
        Product.objects.all().delete()

        html = self.html()

        self.assertNotIn('id="showcaseCarousel"', html)
        self.assertIn('id="showcaseReactRoot"', html)

    def test_it_never_lists_inactive_products_nor_the_cost(self):
        response = self.client.get(self.url)

        self.assertNotContains(response, "Descontinuado")
        self.assertNotContains(response, HIDDEN_NAME)
        self.assertNotContains(response, COST)

    def test_product_names_are_escaped(self):
        make_product(self.categories["pollo"], "<script>alert(1)</script>", "10.00")

        response = self.client.get(self.url)

        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_the_hero_keeps_the_looping_muted_video_with_both_sources_a_poster_and_a_still(self):
        html = self.html()

        self.assertRegex(html, r"<video[^>]*\bmuted\b[^>]*\bloop\b[^>]*\bplaysinline\b")
        self.assertRegex(html, r'<video[^>]*poster="/img/Videos/VideoCarniwebP01-poster\.jpg"')
        self.assertIn('src="/img/Videos/VideoCarniwebP01.webm" type="video/webm"', html)
        self.assertIn('src="/img/Videos/VideoCarniwebP01.mp4" type="video/mp4"', html)
        self.assertRegex(
            html, r'<img data-hero-fallback src="/img/Videos/[^"]+" alt="" width="\d+"'
        )
        self.assertIn("data-hero-playback", html)

    def test_the_video_does_not_start_before_the_motion_preference_is_read(self):
        self.assertNotRegex(self.html(), r"<video[^>]*\bautoplay\b")

    def test_it_declares_the_business_for_search_engines_as_a_data_block(self):
        match = re.search(
            r'<script type="application/ld\+json">(.*?)</script>', self.html(), re.DOTALL
        )

        self.assertIsNotNone(match)
        data = json.loads(match.group(1))
        self.assertEqual(data["@type"], "LocalBusiness")
        self.assertEqual(data["telephone"], "+524442715470")
        self.assertEqual(data["address"]["postalCode"], "78150")

    def test_the_cart_of_the_header_goes_to_the_cart_page_and_counts_what_the_visitor_added(self):
        self.assertRegex(self.html(), r'<a class="[^"]*" href="/carrito/" id="cartBtn"')
        self.assertNotIn("main-header__cart-count", self.html())

        session = self.client.session
        bistec = Product.objects.get(name="Bistec")
        cart.put(cart.PublicSlot(session), cart.make_line(bistec.pk, "weight", "1", "kg"))
        session.save()

        self.assertRegex(self.html(), r'main-header__cart-count">1</span>')

    def test_the_bag_button_and_the_menu_categories_are_copper_buttons(self):
        html = self.html()
        menu = html[html.index('id="site-menu"') : html.index('id="site-contact"')]

        self.assertRegex(
            html,
            r'<a class="site-header__button site-header__cart boton-cobre[^"]*" '
            r'href="/carrito/" id="cartBtn"',
        )
        self.assertIn('aria-label="Carrito"', html)
        self.assertRegex(menu, r'class="site-menu__chip boton-cobre"')
        self.assertEqual(menu.count('class="site-menu__link"'), 6)

    def test_a_post_is_refused(self):
        self.assertEqual(self.client.post(self.url).status_code, 405)


class LandingLayoutTests(TestCase):
    """The landing of S19.5 (#3439 §4): showcase, one image, offers, about, FAQ tiles, contact."""

    @classmethod
    def setUpTestData(cls):
        cls.categories = make_catalogue()
        red = cls.categories["carnes-rojas"]
        cls.bistec = make_product(red, "Bistec", "200.00")
        for index in range(6):
            make_product(red, f"Corte{index}", f"{300 + index}.00")

    def html(self):
        return self.client.get(reverse("ventas:landing")).content.decode()

    def test_the_sections_follow_the_order_eduardo_asked_for(self):
        html = self.html()
        order = [
            html.index(marker)
            for marker in (
                'id="showcase-title"',
                "data-promo-image",
                'id="sobre-nosotros"',
                'id="contacto"',
                'id="preguntas"',
                'id="resenasReactRoot"',
                "<footer",
            )
        ]
        self.assertEqual(order, sorted(order))

    def test_there_is_no_asador_section_and_no_embedded_map(self):
        html = self.html()

        self.assertNotRegex(html, r'id="[^"]*asador')
        self.assertNotIn("<iframe", html)
        self.assertNotIn("maps/embed", html)

    def test_one_image_sits_between_the_showcase_and_the_offers(self):
        html = self.html()
        figure = html[html.index("data-promo-image") : html.index("</figure>")]

        self.assertEqual(html.count("data-promo-image"), 1)
        self.assertIn('src="/img/comercio-v1/portada-mostrador.webp"', figure)
        self.assertRegex(figure, r'alt="[^"]+"')
        self.assertIn('width="1344" height="768"', figure)

    def test_the_one_image_is_described_as_what_it_shows_and_about_does_not_repeat_it(self):
        # The photo is one cut on a board with a knife, not the counter (screenshot review,
        # 2026-11-27); «Sobre nosotros» shows Don Carlos, not a second crop of the same photo.
        html = self.html()
        figure = html[html.index("data-promo-image") : html.index("</figure>")]
        about = html.split('id="sobre-nosotros"', 1)[1].split("</section>", 1)[0]

        alt = re.search(r'alt="([^"]*)"', figure).group(1)
        caption = re.search(r"<figcaption>(.*?)</figcaption>", figure).group(1)
        for text in (alt, caption):
            self.assertNotIn("mostrador", text.lower())
        self.assertIn("tabla", alt)
        self.assertNotIn("portada-mostrador", about)
        self.assertIn('src="/img/mascota/don-carlos-register.webp"', about)
        self.assertRegex(about, r'alt="Don Carlos[^"]+"')

    def test_no_offer_section_is_invented_when_nothing_is_on_offer(self):
        self.assertNotIn('id="ofertas"', self.html())

    def test_a_running_promotion_is_an_offer_with_the_price_it_leaves(self):
        now = timezone.now()
        Promotion.objects.create(
            product=self.bistec,
            kind=Promotion.Kind.PERCENT,
            value=Decimal("10"),
            starts_at=now - timedelta(days=1),
            ends_at=now + timedelta(days=3),
        )
        html = self.html()
        start = html.index('id="ofertas"')
        offers = html[start : html.index("</section>", start)]

        self.assertLess(html.index("data-promo-image"), html.index('id="ofertas"'))
        self.assertIn("Bistec", offers)
        self.assertIn("$180.00", offers)
        self.assertIn("Antes $200.00", offers)
        self.assertIn(f'href="{reverse("ventas:producto", args=[self.bistec.pk])}"', offers)

    def test_an_expired_promotion_is_not_an_offer(self):
        now = timezone.now()
        Promotion.objects.create(
            product=self.bistec,
            kind=Promotion.Kind.PERCENT,
            value=Decimal("10"),
            starts_at=now - timedelta(days=5),
            ends_at=now - timedelta(days=1),
        )
        self.assertNotIn('id="ofertas"', self.html())

    def test_without_promotions_the_packages_of_the_offers_category_are_shown(self):
        packages = Category.objects.create(name="Ofertas", slug="ofertas", order=9)
        make_product(packages, "Paquete parrillero", "899.00", price_unit="piece")
        html = self.html()
        offers = html[html.index('id="ofertas"') :]

        self.assertIn("Paquete parrillero", offers[: offers.index("</section>")])
        self.assertNotIn("Antes $", offers[: offers.index("</section>")])

    def test_the_faq_sits_on_black_tiles(self):
        html = self.html()
        faq = html[html.index('id="preguntas"') : html.index('id="resenasReactRoot"')]

        self.assertEqual(faq.count('<details class="faq-tile"'), 3)

    def test_about_keeps_the_motto_and_who_we_are(self):
        html = self.html()
        about = html.split('id="sobre-nosotros"', 1)[1].split("</section>", 1)[0]

        self.assertIn(NEGOCIO["lema"], about)
        self.assertIn("Quiénes Somos", about)

    def test_the_contact_section_has_every_channel_the_address_with_maps_and_the_hours(self):
        html = self.html()
        contact = html[html.index('id="contacto"') : html.index("<footer")]

        self.assertNotIn("data-embers-local", contact)
        for href in (
            NEGOCIO["telefono_href"],
            NEGOCIO["whatsapp_href"],
            "mailto:contacto@carniceriasenmisericordia.com",
            NEGOCIO["facebook"],
            NEGOCIO["instagram"],
            NEGOCIO["mapa_href"].replace("&", "&amp;"),
        ):
            with self.subTest(href=href):
                self.assertIn(f'href="{href}"', contact)
        self.assertIn(NEGOCIO["direccion"][0], contact)
        # The hours come from ventas/negocio.py (HORARIO), never typed in the template.
        for text in (
            HORARIO["dias"],
            f"{HORARIO['abre']} - {HORARIO['cierra']}",
            HORARIO["cerrado"],
        ):
            with self.subTest(text=text):
                self.assertIn(text, contact)

    def test_the_landing_uses_the_shared_header_footer_and_search_once(self):
        response = self.client.get(reverse("ventas:landing"))
        html = response.content.decode()

        for partial in ("_cabecera", "_pie", "_buscar", "_contacto"):
            self.assertTemplateUsed(response, f"ventas/parciales/{partial}.html")
        self.assertEqual(html.count("<footer"), 1)
        self.assertEqual(html.count("<header"), 2)  # the site's and the assistant's
        self.assertEqual(html.count('id="mainHeader"'), 1)


class SharedWidgetsTests(TestCase):
    """The assistant and the offline notice: one partial, sprite icons wherever they appear."""

    def test_the_landing_and_the_products_page_paint_the_one_chat_partial(self):
        for url in ("/", "/productos/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertTemplateUsed(response, "ventas/parciales/_chat.html")
                self.assertEqual(response.content.decode().count('id="chatPanel"'), 1)

    def test_the_chat_and_the_offline_notice_use_the_sprite_and_no_bootstrap_icons(self):
        for url in ("/", "/productos/"):
            html = self.client.get(url).content.decode()
            chat = html[html.index('class="chat-widget"') :]
            chat = chat[: chat.index("</form>")]
            offline = html[html.index('class="offline-alert') :]
            offline = offline[: offline.index("</div>")]
            for name, part in (("chat", chat), ("offline", offline)):
                with self.subTest(url=url, part=name):
                    self.assertNotIn("bi bi-", part)
                    self.assertIn('<use href="#i-', part)
            for icon in ("i-chat", "i-close", "i-send"):
                self.assertIn(f'<use href="#{icon}">', chat)
            self.assertIn('<use href="#i-wifi-off">', offline)


class Markup(HTMLParser):
    """Collect the tags of a page, to check what the CSP of the site would refuse."""

    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class LandingSecurityTests(TestCase):
    """The CSP only admits 'self': nothing on the page may need more."""

    @classmethod
    def setUpTestData(cls):
        make_catalogue()

    def setUp(self):
        self.response = self.client.get("/")
        parser = Markup()
        parser.feed(self.response.content.decode())
        self.tags = parser.tags

    def test_there_is_no_inline_style_nor_event_handler(self):
        for tag, attributes in self.tags:
            with self.subTest(tag=tag):
                self.assertNotIn("style", attributes)
                self.assertFalse([name for name in attributes if name.startswith("on")])

    def test_every_script_is_a_file_of_the_site_or_a_data_block(self):
        scripts = [attributes for tag, attributes in self.tags if tag == "script"]

        self.assertTrue(scripts)
        for attributes in scripts:
            with self.subTest(script=attributes):
                self.assertTrue(
                    attributes.get("src", "").startswith("/static/vite/")
                    or attributes.get("type") == "application/ld+json"
                )

    def test_no_style_font_or_script_comes_from_another_site(self):
        for tag, attributes in self.tags:
            loads = tag == "script" or attributes.get("rel") in {
                "stylesheet",
                "modulepreload",
                "icon",
            }
            if tag in {"link", "script"} and loads:
                address = attributes.get("href") or attributes.get("src") or ""
                with self.subTest(tag=tag, address=address):
                    self.assertFalse(address.startswith(("http:", "https:", "//")))

    def test_the_policy_of_the_response_admits_only_the_site_for_scripts_and_styles(self):
        policy = self.response.headers["Content-Security-Policy"]

        self.assertIn("script-src 'self';", policy)
        self.assertIn("style-src 'self';", policy)

    def test_every_picture_and_the_video_reserve_their_box(self):
        for tag, attributes in self.tags:
            if tag in {"img", "video"}:
                with self.subTest(
                    tag=tag, source=attributes.get("src") or attributes.get("poster")
                ):
                    self.assertGreater(int(attributes["width"]), 0)
                    self.assertGreater(int(attributes["height"]), 0)

    def test_the_scripts_and_the_styles_come_from_the_vite_build(self):
        html = self.response.content.decode()
        styles = re.findall(r'<link rel="stylesheet" href="([^"]+)"', html)

        self.assertTrue(styles)
        for address in styles:
            self.assertTrue(address.startswith("/static/vite/"), address)
        self.assertRegex(html, r'<script type="module" src="/static/vite/assets/home-[^"]+\.js">')

    def test_bootstrap_is_written_before_the_site_so_the_site_wins(self):
        html = self.response.content.decode()
        files = re.findall(r'<link rel="stylesheet" href="/static/vite/([^"]+)"', html)
        built = Path(settings.BASE_DIR) / "static" / "vite"
        css = "".join((built / name).read_text(encoding="utf-8") for name in files)

        site_starts = css.index(".main-header")
        self.assertIn("--bs-btn-padding-x", css[:site_starts])  # Bootstrap's own rules come first
        self.assertNotIn(".bi-", css[site_starts:])  # and none of Bootstrap Icons after the site's
