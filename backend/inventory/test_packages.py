"""The rules of a package (`inventory.packages`), with the real numbers of the shop's posters."""

from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from inventory import packages
from inventory.models import Category, LandingPick, PackageItem, Product


class PackageCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name="Ofertas", slug="ofertas")

    @classmethod
    def product(cls, name, price, unit="kg", **values):
        return Product.objects.create(
            category=cls.category, name=name, price_per_kg=Decimal(price), price_unit=unit, **values
        )

    def raw(self, product=None, amount="1", **values):
        return {"product": product.pk if product else None, "amount": amount, **values}

    def package(self, name="Paquete Uno", price="1225", lines=None, **values):
        """A saved package; by default it brings one kilo of a new cut."""
        if lines is None:
            lines = [self.raw(self.product(f"Corte de {name}", "100"))]
        product = self.product(name, price, "package", **values)
        packages.save_package(product, 10, packages.clean_lines(lines))
        return product


class CleanLinesTests(PackageCase):
    def assertRefused(self, lines, message):
        with self.assertRaises(ValidationError) as refused:
            packages.clean_lines(lines)
        self.assertIn(message, refused.exception.messages[0])

    def test_a_product_is_counted_in_its_own_unit_whatever_the_browser_says(self):
        rib_eye = self.product("Rib Eye", "230")
        cheese = self.product("Queso Asadero Grande", "90", "piece")
        sausage = self.product("Salchicha para Asar", "75", "package")

        lines = packages.clean_lines(
            [
                self.raw(rib_eye, "1.5", unit="piece"),
                self.raw(cheese, "2", unit="kg", detail="  450   g ", is_extra=True),
                self.raw(sausage, 1),
            ]
        )

        self.assertEqual([line.unit for line in lines], ["kg", "piece", "package"])
        self.assertEqual([line.amount for line in lines], [Decimal("1.5"), Decimal(2), Decimal(1)])
        self.assertEqual([line.is_extra for line in lines], [False, True, False])
        self.assertEqual(lines[1].detail, "450 g")

    def test_a_text_is_accepted_for_what_the_store_does_not_count(self):
        [line] = packages.clean_lines([self.raw(name="Chile güero", unit="kg", is_extra=True)])

        self.assertIsNone(line.product)
        self.assertEqual((line.name, line.unit), ("Chile güero", "kg"))

    def test_an_empty_or_unreadable_package_is_refused(self):
        self.assertRefused([], "Agrega por lo menos un producto")
        for broken in (None, "x", {"a": 1}, ["x"], [{"product": "1; drop", "amount": 1}]):
            with self.subTest(broken=broken):
                self.assertRefused(broken, "No se pudo leer")

    def test_a_package_has_a_maximum_of_lines(self):
        lines = [self.raw(name=f"Salsa {n}", unit="piece") for n in range(packages.MAX_LINES + 1)]

        self.assertRefused(lines, "como máximo 30 renglones")

    def test_a_product_that_is_gone_or_repeated_is_refused(self):
        rib_eye = self.product("Rib Eye", "230")

        self.assertRefused([{"product": 999999, "amount": 1}], "ya no existe")
        self.assertRefused([self.raw(rib_eye), self.raw(rib_eye)], "Rib Eye está repetido")

    def test_a_package_never_brings_another_package(self):
        self.assertRefused([self.raw(self.package("Paquete Mini"))], "ya es un paquete")

    def test_the_amount_is_a_number_above_zero_with_grams_at_most(self):
        rib_eye = self.product("Rib Eye", "230")

        for amount in ("0", "-1", "", "x", "NaN", "Infinity", "1001", None):
            with self.subTest(amount=amount):
                self.assertRefused([self.raw(rib_eye, amount)], "cantidad mayor que cero")
        self.assertRefused([self.raw(rib_eye, "1.0005")], "tres decimales")

    def test_what_is_counted_in_pieces_takes_whole_numbers(self):
        cheese = self.product("Queso Asadero Chico", "45", "piece")

        self.assertRefused([self.raw(cheese, "1.5")], "usa un número entero")
        self.assertRefused([self.raw(name="Salsa", unit="piece", amount="0.5")], "número entero")

    def test_a_text_needs_a_name_and_a_known_unit(self):
        self.assertRefused([self.raw(unit="kg")], "escribe qué es")
        self.assertRefused([self.raw(name="Salsa", unit="lb")], "elige una unidad")
        self.assertRefused([self.raw(name="x" * 81, unit="kg")], "80 caracteres")


class SavePackageTests(PackageCase):
    def test_a_package_has_no_stock_of_its_own(self):
        product = self.package(stock=Decimal("12"), track_stock=True)

        product.refresh_from_db()
        self.assertEqual(product.price_unit, "package")
        self.assertEqual(product.stock, 0)
        self.assertFalse(product.track_stock)
        self.assertEqual(product.package.serves, 10)

    def test_saving_again_replaces_the_lines_in_order(self):
        product = self.package()
        cuts = [self.product("T-Bone", "250"), self.product("Arrachera", "270")]

        packages.save_package(product, 8, packages.clean_lines([self.raw(c) for c in cuts]))

        lines = packages.contents(product)
        self.assertEqual([line.title for line in lines], ["T-Bone", "Arrachera"])
        self.assertEqual([line.position for line in lines], [0, 1])
        self.assertEqual(PackageItem.objects.count(), 2)

    def test_without_a_photo_it_shows_the_one_of_its_first_cut(self):
        plain = self.product("Costilla", "190")
        rib_eye = self.product("Rib Eye", "230", image_url="/img/products/rib-eye.webp")
        lines = [self.raw(plain), self.raw(rib_eye)]

        self.assertEqual(self.package(lines=lines).image_url, "/img/products/rib-eye.webp")
        own = self.package("Paquete Dos", lines=lines, image_url="/img/paquete-dos.webp")
        self.assertEqual(own.image_url, "/img/paquete-dos.webp")

    def test_the_amount_reads_as_people_say_it(self):
        product = self.package(
            lines=[
                self.raw(self.product("Rib Eye", "230"), "1.500"),
                self.raw(self.product("Carbón", "120", "piece"), "2"),
                self.raw(self.product("Chistorra", "85", "package"), "1"),
            ]
        )

        self.assertEqual(
            [line.amount_display for line in packages.contents(product)],
            ["1.5 kg", "2 piezas", "1 paquete"],
        )
        half = self.package("Paquete Dos", lines=[self.raw(self.product("Chorizo", "160"), "0.5")])
        self.assertEqual(packages.contents(half)[0].amount_display, "500 g")

    def test_a_package_is_read_with_its_products_in_one_query(self):
        cuts = [self.raw(self.product(f"Corte {n}", "100")) for n in range(6)]
        product = self.package(lines=cuts)
        product = Product.objects.select_related("package").get(pk=product.pk)

        with self.assertNumQueries(1):
            names = [line.title for line in packages.contents(product)]
        self.assertEqual(len(names), 6)

    def test_a_product_that_is_not_a_package_has_no_contents(self):
        self.assertEqual(packages.contents(self.product("Rib Eye", "230")), [])
        self.assertIsNone(packages.supply(self.product("T-Bone", "250")))

    def test_a_product_inside_a_package_is_not_deleted_from_under_it(self):
        from inventory.services import delete_or_deactivate

        rib_eye = self.product("Rib Eye", "230")
        self.package(lines=[self.raw(rib_eye)])

        self.assertTrue(delete_or_deactivate(rib_eye).deactivated)
        self.assertTrue(Product.objects.filter(pk=rib_eye.pk, is_active=False).exists())


class WorthAndStockTests(PackageCase):
    def test_the_poster_of_paquete_uno_adds_up(self):
        """$1,245 bought one by one, $1,225 as a package."""
        parts = [("T-Bone", "250", "kg"), ("Rib Eye", "230", "kg"), ("Arrachera", "270", "kg")]
        parts += [("Costilla de Cerdo Marinada", "190", "kg"), ("Queso", "90", "piece")]
        parts += [("Salchicha", "75", "package"), ("Chistorra", "85", "package")]
        parts += [("Cebolla Cambray", "55", "piece")]
        lines = packages.clean_lines([self.raw(self.product(*part)) for part in parts])

        self.assertEqual(packages.parts_total(lines), Decimal("1245.00"))

    def test_a_text_adds_nothing_to_what_it_is_worth(self):
        lines = packages.clean_lines([self.raw(name="Limón", unit="kg")])

        self.assertEqual(packages.parts_total(lines), Decimal("0.00"))

    def test_the_scarcest_product_says_how_many_packages_there_are(self):
        rib_eye = self.product("Rib Eye", "230", stock=Decimal("7.5"), track_stock=True)
        arrachera = self.product("Arrachera", "270", stock=Decimal("40"), track_stock=True)
        uncounted = self.product("Alas", "140", stock=Decimal("0"))
        product = self.package(
            lines=[self.raw(rib_eye, "2"), self.raw(arrachera), self.raw(uncounted)]
        )

        self.assertEqual(packages.available_units(product), 3)

    def test_a_cut_also_counts_the_kilos_of_the_piece_it_comes_from(self):
        whole = self.product("Lomo entero", "200", stock=Decimal("5"), track_stock=True)
        steak = self.product("Bistec", "260", source_product=whole)

        self.assertEqual(packages.available_units(self.package(lines=[self.raw(steak, "2")])), 2)

    def test_a_package_of_uncounted_products_has_no_limit(self):
        self.assertIsNone(packages.available_units(self.package()))

    def test_a_cut_that_ran_out_leaves_no_packages_but_does_not_stop_the_sale(self):
        rib_eye = self.product("Rib Eye", "230", stock=Decimal("0"), track_stock=True)

        found = packages.supply(self.package(lines=[self.raw(rib_eye)]))

        self.assertEqual((found.state, found.units), ("available", 0))

    def test_a_cut_out_until_notice_or_off_the_catalogue_stops_the_package(self):
        later = timezone.now() + timedelta(hours=2)
        waits = self.product("T-Bone", "250", availability="available_from", available_from=later)
        for name, values in (
            ("Arrachera", {"availability": "out_until_notice"}),
            ("New York", {"is_active": False}),
        ):
            with self.subTest(name):
                lines = [self.raw(self.product(name, "270", **values)), self.raw(waits)]

                found = packages.supply(self.package(f"Paquete con {name}", lines=lines))

                self.assertEqual((found.state, found.available_from), ("out_until_notice", None))

    def test_a_cut_that_opens_later_makes_the_package_wait_for_the_last_one(self):
        now = timezone.now()
        soon, later = now + timedelta(hours=1), now + timedelta(hours=3)
        lines = [
            self.raw(
                self.product(f"Corte {n}", "100", availability="available_from", available_from=at)
            )
            for n, at in enumerate((soon, later, now - timedelta(hours=1)))
        ]

        found = packages.supply(self.package(lines=lines))
        self.assertEqual((found.state, found.available_from), ("available_from", later))

        open_already = packages.supply(self.package("Paquete Dos", lines=lines[2:]))
        self.assertEqual((open_already.state, open_already.available_from), ("available", None))

    def test_a_text_never_limits_nor_stops_a_package(self):
        found = packages.supply(self.package(lines=[self.raw(name="Limón", unit="kg")]))

        self.assertEqual((found.state, found.units), ("available", None))


class LandingPickTests(PackageCase):
    @classmethod
    def product(cls, name, price, unit="kg", **values):
        """The landing is made of photos: here every product has one unless the test says not."""
        values.setdefault("image_url", "/img/products/corte.webp")
        return super().product(name, price, unit, **values)

    def test_a_product_is_shown_exactly_where_the_admin_says(self):
        product = self.package()

        packages.save_picks(product, ["carousel", "new"])
        self.assertCountEqual(packages.sections_of(product), ["carousel", "new"])
        packages.save_picks(product, ["popular"])
        self.assertEqual(packages.sections_of(product), ["popular"])
        packages.save_picks(product, [])
        self.assertEqual(LandingPick.objects.count(), 0)

    def test_a_full_section_says_who_is_there_and_changes_nothing(self):
        cuts = [self.product(f"Corte {n}", "100") for n in range(3)]
        for cut in cuts:
            packages.save_picks(cut, ["carousel"])
        product = self.package()
        packages.save_picks(product, ["new"])

        with self.assertRaises(ValidationError) as refused:
            packages.save_picks(product, ["carousel"])

        message = refused.exception.messages[0]
        self.assertIn("«Carrusel» ya tiene 3 productos", message)
        self.assertIn("Corte 1", message)
        self.assertEqual(packages.sections_of(product), ["new"])
        packages.save_picks(cuts[0], ["carousel"])  # one that is already there stays

    def test_a_section_shows_what_is_on_sale_in_the_order_it_was_added(self):
        first, hidden, last = (self.product(f"Corte {n}", "100") for n in range(3))
        for cut in (first, hidden, last):
            packages.save_picks(cut, ["new"])
        Product.objects.filter(pk=hidden.pk).update(is_active=False)

        self.assertEqual(packages.picks("new"), [first, last])
        self.assertEqual(packages.picks("popular"), [])

    def test_a_product_without_a_photo_is_refused_instead_of_being_left_out(self):
        plain = self.product("Costilla", "190", image_url="")

        with self.assertRaises(ValidationError) as refused:
            packages.save_picks(plain, ["new"])

        self.assertIn("una foto", refused.exception.messages[0])
        self.assertEqual(LandingPick.objects.count(), 0)
        packages.save_picks(plain, [])  # in no section, it needs no photo

    def test_an_unknown_section_is_refused(self):
        with self.assertRaises(ValidationError):
            packages.save_picks(self.package(), ["footer"])
