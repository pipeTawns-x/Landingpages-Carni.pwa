"""The prices on the signs of the shop are the prices the catalogue starts with.

WALL holds the four signs (Pollo, Puerco, Res, Otros) as they were read from the photos of
2026-12-17: one row per price, with the product of `supabase/seed.sql` that carries it. It is typed
here by hand, apart from the seed, so a slip in one of the two shows up.

The signs are only the starting point of a new database. After that the owner changes prices and
stock in the panel, never here.
"""

from decimal import Decimal

from django.test import SimpleTestCase

from panel.preview_catalog import load_catalog

# (what the sign says, the product that carries it, price in pesos, what the price is for)
WALL = {
    "Pollo": [
        ("Alita adobada", "Alas Adobadas", "140", "kg"),
        ("Surtido", "Surtido de Pollo", "90", "kg"),
        ("Pierna y muslo", "Pierna y Muslo", "80", "kg"),
        ("Filete", "Filete de Pollo", "240", "kg"),
        ("Pechuga con ala", "Pechuga Completa", "130", "kg"),
        ("Pechuga sin ala", "Media Pechuga sin Alas", "140", "kg"),
        ("Nuguets", "Nuggets de Pollo", "140", "kg"),
        ("Fajita empanizada", "Fajita de Pollo Empanizada", "200", "kg"),
        ("Menudencia", "Menudencia de Pollo", "70", "kg"),
    ],
    "Puerco": [
        ("Trocito", "Trocito de Cerdo", "150", "kg"),
        ("Molida", "Molida de Cerdo", "180", "kg"),
        ("Costilla", "Costilla de Cerdo", "160", "kg"),
        ("Lomo", "Lomo de Cerdo", "170", "kg"),
        ("Chuleta natural", "Chuleta de Cerdo", "170", "kg"),
        ("Chuleta ahumada", "Chuleta Ahumada", "160", "kg"),
        ("Espinazo", "Espinazo de Cerdo", "140", "kg"),
        ("Chamorro", "Chamorro de Cerdo", "110", "kg"),
        ("Costilla barbiquiur", "Costilla de Cerdo Barbecue", "170", "kg"),
        ("Costilla marinada", "Costilla de Cerdo Marinada", "190", "kg"),
        ("Pastor", "Carne al Pastor", "160", "kg"),
        ("Bisteck molido", "Bistec Molido de Cerdo", "130", "kg"),
        ("Bisteck", "Bistec de Cerdo", "150", "kg"),
        ("Bisteck para empanizar", "Bistec de Cerdo para Empanizar", "170", "kg"),
        ("Manteca", "Manteca de Cerdo", "60", "kg"),
        ("Rellena", "Rellena", "90", "kg"),
        ("Chorizo", "Chorizo Rojo", "160", "kg"),
        ("Chicharrón prensado", "Chicharrón Prensado", "170", "kg"),
    ],
    "Res": [
        ("Bisteck", "Bistec de Res", "260", "kg"),
        ("Molida mixta", "Molida Mixta", "230", "kg"),
        ("Carne molida", "Molida de Res Especial", "240", "kg"),
        ("Carne para deshebrar", "Falda para Deshebrar", "240", "kg"),
        ("Carne para cocido", "Carne para Cocido", "180", "kg"),
        ("Milanesa preparada", "Milanesa Preparada", "190", "kg"),
        ("Filete", "Filete Mignon", "380", "kg"),
        ("Hígado", "Hígado de Res", "110", "kg"),
        ("R-Bay", "Rib Eye", "230", "kg"),
        ("New York", "New York Strip", "220", "kg"),
        ("T Bone", "T-Bone", "250", "kg"),
        ("Diezmillo", "Diezmillo", "230", "kg"),
        ("Aguja", "Aguja de Res", "230", "kg"),
        ("Tomahok", "Tomahawk", "520", "kg"),
        ("Costilla norteña", "Costilla Norteña", "210", "kg"),
        ("Arrachera", "Arrachera", "270", "kg"),
        ("Picaña", "Picaña", "270", "kg"),
        ("Tripa", "Tripa de Res", "140", "kg"),
    ],
    "Otros": [
        ("Chistorra", "Chistorra", "85", "package"),
        ("Filete tilapia", "Filete de Tilapia", "180", "kg"),
        ("Papa francesa", "Papa Francesa", "90", "kg"),
        ("Salchicha para asar", "Salchicha para Asar", "75", "package"),
        ("Queso panela", "Queso Panela", "140", "kg"),
        ("Papas gajo", "Papas Gajo", "100", "kg"),
        # Handwritten, two pieces: «$90 (pza grande)» and «$45 (pza chica)».
        ("Queso asadero, pieza grande", "Queso Asadero Grande", "90", "piece"),
        ("Queso asadero, pieza chica", "Queso Asadero Chico", "45", "piece"),
        # Handwritten too. The label shows two packages and a second price, 150 per kilo; which of
        # the two is which is still to be asked, so only the first price is loaded.
        ("Tocino", "Tocino", "180", "kg"),
        ("Chorizo argentino", "Chorizo Argentino", "140", "package"),
    ],
}

# The products of before the signs. Orders and the SQL tests name them by id, which is their place
# in the seed: the new ones go after them, never in between.
PRODUCTS_BEFORE_THE_SIGNS = 53
PLACES = {
    1: "Bistec de Res",
    2: "Molida de Res Especial",
    41: "Paquete Asador 4 a 6 Personas",
    43: "Paquete Carnitas por Kilo",
    53: "Cebolla Cambray",
}


class WallPricesTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.products = load_catalog().products
        cls.by_name = {product.name: product for product in cls.products}

    def test_every_price_of_the_signs_is_in_the_catalogue_with_its_unit(self):
        for sign, labels in WALL.items():
            for label, name, price, unit in labels:
                with self.subTest(sign=sign, label=label):
                    self.assertIn(name, self.by_name)
                    product = self.by_name[name]
                    self.assertEqual(
                        (product.price_per_kg, product.price_unit), (Decimal(price), unit)
                    )

    def test_each_price_of_the_signs_has_its_own_product(self):
        names = [name for labels in WALL.values() for _label, name, _price, _unit in labels]

        self.assertEqual(len(names), len(set(names)))

    def test_the_products_of_before_keep_their_place(self):
        self.assertEqual(
            {place: self.products[place - 1].name for place in PLACES},
            PLACES,
        )

    def test_the_new_products_are_the_ones_the_signs_add(self):
        before = {product.name for product in self.products[:PRODUCTS_BEFORE_THE_SIGNS]}
        on_the_wall = {name for labels in WALL.values() for _label, name, _price, _unit in labels}

        new = [product.name for product in self.products[PRODUCTS_BEFORE_THE_SIGNS:]]

        self.assertEqual(len(new), 34)
        self.assertEqual(sorted(new), sorted(on_the_wall - before))

    def test_the_new_products_have_no_stock_and_no_photo_until_someone_gives_them(self):
        """Nobody has counted them nor taken their photo: the seed does not make either up.

        The T-Bone is the exception: the project already had a photo of one, without a product.
        """
        photos = {"T-Bone": "/img/products/ney_york_strip.webp"}
        for product in self.products[PRODUCTS_BEFORE_THE_SIGNS:]:
            with self.subTest(product=product.name):
                self.assertEqual(
                    (product.image_url, product.stock),
                    (photos.get(product.name, ""), Decimal("0")),
                )

    def test_a_quarter_of_a_kilo_is_the_least_and_a_piece_or_a_package_has_no_least(self):
        for product in self.products[PRODUCTS_BEFORE_THE_SIGNS:]:
            with self.subTest(product=product.name):
                least = Decimal("0.250") if product.price_unit == "kg" else Decimal("0")
                self.assertEqual(product.min_quantity_kg, least)
        for name in ("Chistorra", "Chorizo Argentino"):
            with self.subTest(product=name):
                self.assertEqual(self.by_name[name].min_quantity_kg, Decimal("0"))
