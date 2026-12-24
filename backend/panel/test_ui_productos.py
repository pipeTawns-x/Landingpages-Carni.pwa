"""UI tests of the product page of the panel (inventory:detail), round 2.

Eduardo's Productos item: sale modes, prices and promotions. What exists (backend, verified):
`sale_modes` is derived from `price_unit` ("weight" | "money" | "pieces"); prices are MXN; the
cost lives in `ProductCost`, written by Compras; promotions are `product.promotions`. The page
shows them read-only and points to where each one is changed.
"""

import re
from decimal import Decimal

from django.urls import reverse

from inventory.models import ProductCost
from panel.test_descuentos import DiscountsTestCase


def section(html, heading_id):
    match = re.search(
        rf'<section[^>]*aria-labelledby="{heading_id}".*?</section>', html, flags=re.S
    )
    return match.group(0) if match else ""


def text_of(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


class ProductPageTests(DiscountsTestCase):
    def html(self, product):
        response = self.client.get(reverse("inventory:detail", args=[product.pk]))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_a_kilo_product_says_it_sells_by_weight_by_amount(self):
        text = text_of(section(self.html(self.store["bistec"]), "datos-titulo"))

        self.assertIn("Se vende por", text)
        self.assertIn("Peso", text)
        self.assertIn("Monto en pesos", text)

    def test_a_piece_product_says_it_sells_only_by_whole_piece(self):
        product = self.store["camiseta"]

        text = text_of(section(self.html(product), "datos-titulo"))

        self.assertIn("Pieza entera", text)
        self.assertNotIn("Peso", text)

    def test_the_cost_comes_from_compras_and_the_page_says_so(self):
        product = self.store["bistec"]
        ProductCost.objects.create(product=product, cost_per_kg=Decimal("150.00"))

        card = text_of(section(self.html(product), "costo-titulo"))

        self.assertIn("$150.00", card)
        self.assertIn("«Entradas y conteo»", card)

    def test_without_a_cost_the_page_points_to_compras(self):
        card = section(self.html(self.store["bistec"]), "costo-titulo")

        self.assertIn("Sin costo registrado", card)
        self.assertIn("/panel/inventario/?seccion=entradas", card)

    def test_the_product_lists_its_promotions_and_links_to_descuentos(self):
        self.create()  # 10 % on bistec, from today for seven days.

        card = section(self.html(self.store["bistec"]), "promos-titulo")

        self.assertIn("10 %", text_of(card))
        self.assertIn("/panel/inventario/?seccion=descuentos", card)

    def test_without_promotions_it_says_so(self):
        card = section(self.html(self.store["molida"]), "promos-titulo")

        self.assertIn("Sin descuentos", card)
