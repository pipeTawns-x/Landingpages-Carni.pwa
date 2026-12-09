"""Round 3, the card of the catalogue: the real stock in Eduardo's words.

"La tarjeta muestra el stock real («quedan 8 kg» / «quedan 5 piezas»)." The card reads
`producto.stock` and `producto.stock_unit` that the catalogue view already provides; nothing is
asked of the database from the template. Spanish agrees in number: one piece, "Queda 1 pieza".
"""

import re
from decimal import Decimal

from inventory.models import Product
from ventas.tests import test_products_page as base


class CardStockTests(base.ProductsPageCase):
    def stock_of(self, product, amount):
        Product.objects.filter(pk=product.pk).update(stock=Decimal(amount))
        html = self.catalogue_page()
        card = re.search(
            rf'<li class="tw-card-shell[^"]*"[^>]*>'
            rf"(?:(?!</li>).)*?{product.name}(?:(?!</li>).)*</li>",
            html,
        )
        self.assertIsNotNone(card, f"no card for {product.name}")
        return re.search(r'stock-badge[^"]*">([^<]*)<', card.group(0)).group(1)

    def test_kilos_read_as_quedan_8_kg(self):
        self.assertEqual(self.stock_of(self.molida, "8.000"), "Quedan 8 kg")

    def test_pieces_read_as_quedan_5_piezas(self):
        self.assertEqual(self.stock_of(self.camiseta, "5.000"), "Quedan 5 piezas")

    def test_a_fraction_of_a_kilo_keeps_its_decimal(self):
        self.assertEqual(self.stock_of(self.molida, "0.500"), "Quedan 0.5 kg")

    def test_the_last_piece_and_the_last_kilo_are_singular(self):
        self.assertEqual(self.stock_of(self.camiseta, "1.000"), "Queda 1 pieza")
        self.assertEqual(self.stock_of(self.molida, "1.000"), "Queda 1 kg")

    def test_no_stock_still_sells(self):
        self.assertEqual(self.stock_of(self.molida, "0"), "Sin stock: sale en segundo lote")
