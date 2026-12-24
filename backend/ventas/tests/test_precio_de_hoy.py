"""The price of today: a running discount shows wherever a price is shown.

The store charged the discount and every page kept showing the list price: the card said $200, the
bag charged $180. Each page that says a price says the one the store charges today, with the list
price crossed out beside it, and a discount that is over, to come or switched off shows nowhere.
"""

import json
import re
from datetime import timedelta
from decimal import Decimal

from django.test import Client
from django.urls import reverse
from django.utils import timezone

from inventory.models import LandingPick, Product, Promotion
from panel import asistente
from ventas import catalog
from ventas.tests.support import SalesTestCase


def promote(product, value="10", kind="percent", starts=-1, ends=1, active=True):
    now = timezone.now()
    return Promotion.objects.create(
        product=product,
        kind=kind,
        value=Decimal(value),
        starts_at=now + timedelta(hours=starts),
        ends_at=now + timedelta(hours=ends),
        is_active=active,
    )


def words(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


class TodayTests(SalesTestCase):
    def setUp(self):
        super().setUp()
        self.bistec = self.store["bistec"]
        self.customer = Client()

    def price(self):
        found = catalog.active_products().get(pk=self.bistec.pk)
        return found.current_price, found.sale_price

    def page(self, name, *args, **query):
        return self.customer.get(reverse(name, args=args), query).content.decode()


class RuleTests(TodayTests):
    def test_a_running_discount_is_the_price_of_today(self):
        promote(self.bistec)

        self.assertEqual(self.price(), (Decimal("180.00"), Decimal("180.00")))

    def test_only_the_one_that_runs_now_counts(self):
        promote(self.bistec, starts=1, ends=2)
        promote(self.bistec, starts=-3, ends=-2)
        promote(self.bistec, active=False)

        self.assertEqual(self.price(), (Decimal("200.00"), None))

    def test_a_fixed_price_above_the_list_price_is_not_a_discount(self):
        promote(self.bistec, "250", kind="fixed_price")

        self.assertEqual(self.price(), (Decimal("200.00"), None))

    def test_the_page_and_the_charge_say_the_same(self):
        for kind, value in (("percent", "12.5"), ("amount_off", "35"), ("fixed_price", "149.90")):
            with self.subTest(kind=kind):
                Promotion.objects.all().delete()
                promote(self.bistec, value, kind=kind)

                quoted = self.customer.get(
                    reverse("ventas:producto_cotizar", args=[self.bistec.pk]),
                    {"mode": "weight", "amount": "1", "unit": "kg"},
                ).json()

                self.assertEqual(quoted["total"], f"{self.price()[0]:.2f}")

    def test_a_list_costs_one_more_query_whatever_its_length(self):
        promote(self.bistec)
        for number in range(10):
            Product.objects.create(
                category=self.store["meat"], name=f"Corte {number}", price_per_kg=Decimal("90")
            )

        with self.assertNumQueries(2):
            prices = [product.current_price for product in catalog.active_products()]

        self.assertIn(Decimal("180.00"), prices)


class StoreTests(TodayTests):
    """What a customer reads before the bag."""

    def setUp(self):
        super().setUp()
        Product.objects.filter(category=self.store["meat"]).update(image_url="img/corte.webp")
        promote(self.bistec)

    def assert_discounted(self, text):
        self.assertRegex(text, r"\$180(\.00)?\b")
        self.assertRegex(text, r"Antes \$200(\.00)?\b")

    def test_the_card_of_the_catalogue(self):
        html = self.page("ventas:catalogo")
        card = re.search(
            rf'<li class="tw-card-shell[^>]*data-product-id="{self.bistec.pk}".*?</li>', html, re.S
        )

        self.assert_discounted(words(card.group(0)))
        self.assertIn("$81.65 / lb", words(card.group(0)))

    def test_the_card_of_a_product_without_a_discount_keeps_its_one_price(self):
        molida = self.store["molida"]
        html = self.page("ventas:catalogo")
        card = re.search(
            rf'<li class="tw-card-shell[^>]*data-product-id="{molida.pk}".*?</li>', html, re.S
        )

        self.assertIn("$140", words(card.group(0)))
        self.assertNotIn("Antes", words(card.group(0)))

    def test_the_page_of_the_product(self):
        html = self.page("ventas:producto", self.bistec.pk)
        price = re.search(r'<p class="ficha__precio">.*?</p>', html, re.S).group(0)
        bar = re.search(r'<span class="ficha__barra-precio">.*?</p>', html, re.S).group(0)

        self.assert_discounted(words(price))
        self.assertIn("$180.00 / kg", words(bar))
        self.assertIn('content="Bistec: $180.00 / kg.', html)

    def test_the_similar_products(self):
        html = self.page("ventas:producto", self.store["molida"].pk)
        similar = html[html.index("relacionados-titulo") :]

        self.assert_discounted(words(similar))

    def test_the_live_search(self):
        (hit,) = self.customer.get(reverse("ventas:buscar"), {"q": "bistec"}).json()["resultados"]

        self.assertEqual(hit["precio"], "180.00")

    def test_the_landing(self):
        LandingPick.objects.create(product=self.store["molida"], section="carousel", position=0)
        LandingPick.objects.create(product=self.bistec, section="popular", position=0)
        html = self.page("ventas:landing")
        card = re.search(r'<li class="showcase-card".*?</li>', html, re.S).group(0)

        self.assert_discounted(words(card))

    def test_the_first_slide_of_the_landing(self):
        LandingPick.objects.create(product=self.bistec, section="carousel", position=0)
        html = self.page("ventas:landing")
        slide = re.search(r'<p class="showcase__slide-price">.*?</p>', html, re.S).group(0)

        self.assert_discounted(words(slide))


class PanelTests(TodayTests):
    """What the staff reads: the counter and the chat."""

    def setUp(self):
        super().setUp()
        promote(self.bistec)

    def test_the_search_of_the_counter_gives_both_prices(self):
        (hit,) = self.client.get(reverse("ventas:caja_buscar"), {"q": "bistec"}).json()["results"]

        self.assertEqual((hit["price_per_kg"], hit["list_price"]), ("180.00", "200.00"))

    def test_a_product_without_a_discount_has_no_list_price_apart(self):
        (hit,) = self.client.get(reverse("ventas:caja_buscar"), {"q": "molida"}).json()["results"]

        self.assertEqual((hit["price_per_kg"], hit["list_price"]), ("140.00", None))

    def test_the_quote_of_the_counter_says_what_the_discount_took_off(self):
        lines = [
            {"product_id": self.bistec.pk, "mode": "weight", "amount": "2", "unit": "kg"},
            {"product_id": self.store["molida"].pk, "mode": "weight", "amount": "1", "unit": "kg"},
        ]
        answer = self.client.post(
            reverse("ventas:caja_cotizar"),
            json.dumps({"lines": lines, "currency": "MXN"}),
            content_type="application/json",
        ).json()

        self.assertEqual((answer["total_mxn"], answer["discount_mxn"]), ("500.00", "40.00"))
        self.assertEqual([line["discount_mxn"] for line in answer["lines"]], ["40.00", "0.00"])

    def test_the_counter_without_javascript_shows_both(self):
        html = self.client.get(reverse("ventas:nueva"), {"q": "bistec"}).content.decode()

        self.assertIn("Antes $200.00", words(html))
        self.assertIn("$180.00 / kg", words(html))

    def test_the_chat_answers_with_the_price_of_today(self):
        (row,) = asistente.reply("¿Cuánto cuesta el bistec?").rows

        self.assertEqual(row.value, "$180.00 / kg")
        self.assertIn("antes $200.00", row.note)
