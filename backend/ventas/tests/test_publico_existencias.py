"""Round 3: one stock badge, one rule ("Queda"/"Quedan"), in the three places a cut is shown.

The rule lives in `parciales/_existencias.html`; the catalogue card, the cards of the landing and
the sheet of a product include it, so the words never drift apart. Eduardo's examples are
«quedan 8 kg» and «quedan 5 piezas».
"""

import re
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.template.loader import render_to_string
from django.test import TestCase
from django.urls import reverse

from inventory.models import Product
from ventas.tests import test_landing as landing

PARTIAL = "ventas/parciales/_existencias.html"
TEMPLATES = Path(settings.BASE_DIR) / "ventas" / "templates" / "ventas"


class PartialRuleTests(TestCase):
    def say(self, **fields):
        product = Product(name="X", price_per_kg=Decimal("1"), **fields)
        text = render_to_string(PARTIAL, {"producto": product}).strip()
        return re.sub(r"<[^>]+>", "", text)

    def test_kilos_pieces_and_the_last_one(self):
        self.assertEqual(self.say(stock=Decimal("8")), "Quedan 8 kg")
        self.assertEqual(self.say(stock=Decimal("5"), stock_unit="piece"), "Quedan 5 piezas")
        self.assertEqual(self.say(stock=Decimal("1")), "Queda 1 kg")
        self.assertEqual(self.say(stock=Decimal("1"), stock_unit="piece"), "Queda 1 pieza")

    def test_empty_stock_and_the_owners_availability_come_first(self):
        self.assertEqual(self.say(stock=Decimal("0")), "Sin stock: sale en segundo lote")
        self.assertEqual(
            self.say(stock=Decimal("9"), availability="out_until_notice"),
            "Sin stock hasta nuevo aviso",
        )

    def test_it_marks_the_empty_ones_with_the_modifier_of_the_class_it_was_given(self):
        product = Product(name="X", price_per_kg=Decimal("1"), stock=Decimal("0"))
        html = render_to_string(PARTIAL, {"producto": product, "clase": "ficha__existencias"})
        self.assertIn('class="ficha__existencias ficha__existencias--out"', html)
        html = render_to_string(PARTIAL, {"producto": product})
        self.assertIn('class="tw-card-shell__stock-badge tw-card-shell__stock-badge--out"', html)


class StoreCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.categories = landing.make_catalogue()
        cls.pollo = cls.categories["pollo"]

    def get(self, url):
        return re.sub(r"\s+", " ", self.client.get(url).content.decode())


class LandingCardsTests(StoreCase):
    def cards(self):
        # Seven slides' worth of dearer cuts first: the four cheapest of these are the cards.
        for number in range(11):
            landing.make_product(self.pollo, f"Pieza {number:02d}", f"{50 + number}.00")
        Product.objects.filter(name="Pieza 04").update(stock=Decimal("8.000"))
        Product.objects.filter(name="Pieza 03").update(stock=Decimal("1.000"))
        Product.objects.filter(name="Pieza 02").update(stock=Decimal("0"))
        html = self.get(reverse("ventas:landing"))
        return {
            name: re.search(
                rf'<li class="showcase-card".*?showcase-card__name">{name}</h3>.*?</li>', html
            ).group(0)
            for name in ("Pieza 04", "Pieza 03", "Pieza 02")
        }

    def test_each_card_of_the_landing_says_how_much_is_left(self):
        cards = self.cards()

        self.assertIn(">Quedan 8 kg<", cards["Pieza 04"])
        self.assertIn(">Queda 1 kg<", cards["Pieza 03"])
        self.assertIn(">Sin stock: sale en segundo lote<", cards["Pieza 02"])

    def test_the_badge_sits_on_the_photo_like_the_one_of_the_catalogue(self):
        card = self.cards()["Pieza 04"]
        frame = card[card.index("showcase-card__frame") : card.index("showcase-card__body")]

        self.assertIn("tw-card-shell__stock-badge", frame)


class SheetTests(StoreCase):
    def test_the_sheet_of_a_product_says_how_much_is_left(self):
        molida = landing.make_product(self.pollo, "Molida", "140.00", stock=Decimal("8.000"))
        camiseta = landing.make_product(
            self.categories["merch"], "Camiseta", "250.00", price_unit="piece", stock=Decimal("5")
        )

        self.assertRegex(
            self.get(reverse("ventas:producto", args=[molida.pk])),
            r'class="ficha__existencias">Quedan 8 kg<',
        )
        self.assertRegex(
            self.get(reverse("ventas:producto", args=[camiseta.pk])),
            r'class="ficha__existencias">Quedan 5 piezas<',
        )


class OneImplementationTests(TestCase):
    def test_the_rule_is_written_once(self):
        for name in ("parciales/_tarjeta_producto.html", "parciales/_ficha.html", "index.html"):
            source = (TEMPLATES / name).read_text(encoding="utf-8")
            with self.subTest(template=name):
                self.assertIn("parciales/_existencias.html", source)
                self.assertNotIn("Quedan", source)
                self.assertNotIn("Queda ", source)
        self.assertIn("Queda", (TEMPLATES / "parciales/_existencias.html").read_text("utf-8"))
