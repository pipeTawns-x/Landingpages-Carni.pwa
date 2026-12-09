"""Round 4: the cover of the landing, the catalogue headline and the rest of the finish review.

The hero is decided in docs/design/loop-final.md 2.2 (the headline in Fraunces over the film, one
primary button below it) and the owner asked for the two ways in, "Ver productos" and "Pedir por
WhatsApp". Nothing here hides content by default: the page is complete without a script.
"""

import re

from django.test import TestCase
from django.urls import reverse

from ventas.negocio import NEGOCIO
from ventas.tests import test_landing as landing


def squeeze(html):
    return re.sub(r"\s+", " ", html)


class CoverTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.categories = landing.make_catalogue()

    def hero(self):
        html = squeeze(self.client.get(reverse("ventas:landing")).content.decode())
        start = html.index('<section class="hero-section')
        return html, html[start : html.index("</section>", start)]

    def test_the_headline_is_visible_over_the_film_and_is_the_only_h1(self):
        html, hero = self.hero()

        self.assertEqual(html.count("<h1"), 1)
        self.assertRegex(hero, r'<h1 class="home-hero-video__title"[^>]*>')
        self.assertNotIn("visually-hidden", re.search(r"<h1[^>]*>", html).group(0))
        text = re.sub(r"<[^>]+>", "", re.search(r"<h1.*?</h1>", hero).group(0))
        self.assertEqual(re.sub(r"\s+", " ", text).strip(), "Cortes premium a tu puerta")

    def test_the_headline_words_are_wrapped_to_enter_one_by_one_and_hidden_by_nothing(self):
        _, hero = self.hero()
        title = re.search(r"<h1.*?</h1>", hero).group(0)

        self.assertEqual(title.count('class="hero-word"'), 5)
        self.assertNotIn("hidden", title)
        self.assertNotIn("style=", title)

    def test_one_primary_button_and_one_quiet_way_in_sit_under_the_headline(self):
        _, hero = self.hero()
        actions = re.search(r'<div class="home-hero-video__actions">(.*?)</div>', hero).group(1)
        links = re.findall(r"<a [^>]*>[^<]*</a>", actions)

        self.assertEqual(len(links), 2)
        primary, quiet = links
        self.assertRegex(
            primary, rf'class="home-hero-video__cta" href="{reverse("ventas:catalogo")}"'
        )
        self.assertTrue(primary.endswith(">Ver productos</a>"))
        self.assertIn("home-hero-video__cta--quiet", quiet)
        self.assertIn(f'href="{NEGOCIO["whatsapp_href"]}', quiet)
        self.assertIn('rel="noopener noreferrer"', quiet)
        self.assertTrue(quiet.endswith(">Pedir por WhatsApp</a>"))
        self.assertEqual(actions.count('home-hero-video__cta"'), 1)

    def test_there_is_no_card_or_black_box_over_the_film(self):
        _, hero = self.hero()

        for forbidden in ("card", "caja", "panel"):
            self.assertNotIn(forbidden, hero.lower().replace("home-hero", ""))


class RevealsAreVisibleByDefaultTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.categories = landing.make_catalogue()
        for number in range(11):
            landing.make_product(
                cls.categories["pollo"], f"Pieza {number:02d}", f"{50 + number}.00"
            )

    def test_the_category_tiles_and_the_cards_carry_nothing_that_hides_them(self):
        html = self.client.get(reverse("ventas:landing")).content.decode()
        tiles = re.findall(r"<article class=\"category-card[^>]*>", html)
        cards = re.findall(r"<li class=\"showcase-card\"[^>]*>", html)

        self.assertGreaterEqual(len(tiles), 4)
        self.assertEqual(len(cards), 4)
        for tag in tiles + cards:
            self.assertNotRegex(tag, r"hidden|opacity|style=|is-hidden|invisible")
        for tag in tiles:
            self.assertIn("is-visible", tag)


class CatalogueHeadlineTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.categories = landing.make_catalogue()
        cls.pollo = landing.make_product(cls.categories["pollo"], "Alas", "99.00")

    def page(self):
        return squeeze(self.client.get(reverse("ventas:catalogo")).content.decode())

    def test_the_eyebrow_is_gone_and_the_headline_is_short_with_one_supporting_line(self):
        html = self.page()
        header = html[html.index('class="tw-catalog-shell__header"') :]
        header = header[: header.index('<div class="tw-filter-carril">')]

        self.assertNotIn("Catálogo Maestro", html)
        self.assertNotIn("tw-kicker", header)
        self.assertRegex(header, r'<h2 id="catalogo-titulo"[^>]*>Elige tu corte</h2>')
        self.assertEqual(header.count("<p"), 1)

    def test_the_card_no_longer_repeats_the_category_above_the_name(self):
        html = self.page()

        self.assertNotIn("tw-card-shell__category", html)
        self.assertIn('data-categoria="pollo"', html)

    def test_the_card_action_is_an_outline_and_no_card_is_a_red_fill(self):
        # loop-final 2.3: "en la rejilla del Catálogo hay 0 botones con relleno #DC2626".
        html = self.page()

        self.assertNotIn("tw-button--primary", html)
        self.assertEqual(html.count("tw-button--ghost tw-card-shell__enlace"), 1)
        self.assertIn('aria-label="Configurar y agregar Alas"', html)
