"""The package builder of the panel, the landing choices and what the product pages do with them."""

import json
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from inventory import packages
from inventory.models import Category, LandingPick, PackageItem, Product
from panel.inventario import address
from panel.tests import sign_in_as_panel_admin

CREATE = "/panel/productos/paquetes/nuevo/"
PHOTO = "/img/products/tomahawk.webp"
NEEDS_PHOTO = "Ponle una foto antes de mostrarlo en la portada."
NOTE = "Lo que elijas sale primero."


def update_url(product):
    return f"/panel/productos/paquetes/{product.pk}/editar/"


class Case(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.meats = Category.objects.create(name="Cortes", slug="cortes")
        cls.offers = Category.objects.create(name="Ofertas", slug="ofertas")
        cls.rib_eye = cls.product("Rib Eye", "230", image_url="/img/products/tomahawk.webp")
        cls.cheese = cls.product("Queso Asadero Grande", "90", "piece")

    @classmethod
    def product(cls, name, price, unit="kg", **values):
        values.setdefault("category", cls.meats)
        return Product.objects.create(
            name=name, price_per_kg=Decimal(price), price_unit=unit, **values
        )

    def lines(self, **cheese):
        return json.dumps(
            [
                {"product": self.rib_eye.pk, "amount": "1.5", "detail": "", "is_extra": False},
                {
                    "product": self.cheese.pk,
                    "amount": "1",
                    "detail": "450 g",
                    "is_extra": True,
                    **cheese,
                },
            ]
        )

    def data(self, **changes):
        return {
            "name": "Paquete Uno",
            "description": "Para el asador",
            "category": self.offers.pk,
            "serves": "10",
            "price_per_kg": "1225",
            "image_url": "",
            "is_active": "on",
            "lineas": self.lines(),
            "portada_shown": "1",
            **changes,
        }

    def saved(self, name="Paquete Uno", price="1225"):
        product = self.product(name, price, "package", category=self.offers)
        packages.save_package(product, 10, packages.clean_lines(json.loads(self.lines())))
        return product

    def fill(self, section, count):
        for number in range(count):
            product = self.product(f"Elegido {section} {number}", "10", image_url=PHOTO)
            packages.save_picks(product, [section])


class GuardTests(Case):
    def test_without_an_admin_session_nothing_is_shown_or_written(self):
        product = self.saved()
        before = Product.objects.count()
        for url in (CREATE, update_url(product)):
            for response in (self.client.get(url), self.client.post(url, self.data(name="X"))):
                with self.subTest(url=url, status=response.status_code):
                    self.assertIn(response.status_code, (302, 403))
                    self.assertNotIn("Paquete Uno", response.content.decode())
        self.assertEqual(Product.objects.count(), before)
        product.refresh_from_db()
        self.assertEqual(product.name, "Paquete Uno")


class BuilderTests(Case):
    def setUp(self):
        sign_in_as_panel_admin(self.client)

    def test_the_addresses_have_names(self):
        self.assertEqual(reverse("inventory:package_create"), CREATE)
        self.assertEqual(reverse("inventory:package_update", args=[7]), update_url(Product(pk=7)))

    def test_a_new_package_starts_in_ofertas_with_the_catalogue_for_the_island(self):
        self.saved()

        response = self.client.get(CREATE)

        self.assertEqual(response.context["form"]["category"].value(), self.offers.pk)
        catalog = response.context["catalog"]
        self.assertEqual(
            {(item["name"], item["price"], item["unit"]) for item in catalog},
            {("Rib Eye", "230.00", "kg"), ("Queso Asadero Grande", "90.00", "piece")},
        )
        self.assertContains(response, 'name="lineas"')
        self.assertContains(response, "csrfmiddlewaretoken")

    def test_create_writes_the_product_its_contents_and_the_landing(self):
        response = self.client.post(CREATE, self.data(portada=["new", "popular"]))

        product = Product.objects.get(name="Paquete Uno")
        self.assertRedirects(response, address("paquetes"))
        self.assertEqual((product.price_unit, product.price_per_kg), ("package", Decimal("1225")))
        self.assertEqual((product.category, product.stock), (self.offers, 0))
        self.assertEqual(product.image_url, self.rib_eye.image_url)
        self.assertEqual(product.package.serves, 10)
        self.assertEqual(
            [line.amount_display for line in packages.contents(product)], ["1.5 kg", "1 pieza"]
        )
        self.assertEqual(sorted(packages.sections_of(product)), ["new", "popular"])

    def test_edit_shows_what_it_brings_and_replaces_it(self):
        product = self.saved()

        shown = json.loads(self.client.get(update_url(product)).context["form"]["lineas"].value())
        self.assertEqual([line["amount"] for line in shown], ["1.5", "1"])
        self.assertEqual(shown[1]["detail"], "450 g")

        response = self.client.post(
            update_url(product),
            self.data(
                name="Paquete Dos",
                lineas=json.dumps([{"product": self.rib_eye.pk, "amount": "2"}]),
            ),
        )

        self.assertRedirects(response, address("paquetes"))
        product.refresh_from_db()
        self.assertEqual(product.name, "Paquete Dos")
        self.assertEqual([i.amount for i in packages.contents(product)], [Decimal(2)])

    def test_a_new_price_asks_to_be_confirmed_and_keeps_both_sections(self):
        product = self.saved()
        data = self.data(price_per_kg="1300", portada=["new", "popular"])

        first = self.client.post(update_url(product), data)

        self.assertTemplateUsed(first, "inventory/product_confirm_price_change.html")
        product.refresh_from_db()
        self.assertEqual(product.price_per_kg, Decimal("1225"))
        resent = {}
        for key, value in first.context["hidden_fields"]:
            resent.setdefault(key, []).append(value)
        self.client.post(update_url(product), {**resent, "confirm": "1"})
        product.refresh_from_db()
        self.assertEqual(product.price_per_kg, Decimal("1300"))
        self.assertEqual(sorted(packages.sections_of(product)), ["new", "popular"])

    def test_broken_json_is_refused_and_nothing_is_written(self):
        for broken in ("{", "[" * 100000, "null", ""):
            with self.subTest(broken=broken[:5]):
                response = self.client.post(CREATE, self.data(lineas=broken))

                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["form"]["lineas"].errors)
        self.assertFalse(Product.objects.filter(name="Paquete Uno").exists())

    def test_an_error_keeps_what_she_built_on_screen(self):
        lines = self.lines(amount="1.5")

        response = self.client.post(CREATE, self.data(lineas=lines))

        self.assertContains(response, "usa un número entero")
        self.assertEqual(response.context["form"]["lineas"].value(), lines)

    def test_a_full_section_shows_its_message_and_saves_nothing(self):
        self.fill("carousel", 3)
        product = self.saved()

        created = self.client.post(CREATE, self.data(name="Paquete Dos", portada=["carousel"]))
        edited = self.client.post(
            update_url(product), self.data(name="Otro nombre", portada=["carousel"])
        )

        for response in (created, edited):
            self.assertContains(response, "ya tiene 3 productos")
            self.assertContains(response, "3 de 3")
        self.assertFalse(Product.objects.filter(name="Paquete Dos").exists())
        product.refresh_from_db()
        self.assertEqual(product.name, "Paquete Uno")

    def test_a_package_without_any_photo_is_not_put_on_the_landing(self):
        lines = json.dumps([{"product": self.cheese.pk, "amount": "1"}])

        response = self.client.post(CREATE, self.data(lineas=lines, portada=["new"]))

        self.assertContains(response, NEEDS_PHOTO)
        self.assertContains(response, NOTE)
        self.assertFalse(Product.objects.filter(name="Paquete Uno").exists())

    def test_text_with_html_is_escaped_everywhere(self):
        attack = "</script><script>alert(1)</script>"
        self.product(attack, "10")

        response = self.client.post(
            CREATE,
            self.data(
                name=attack,
                lineas=json.dumps([{"product": None, "name": attack, "amount": "x", "unit": "kg"}]),
            ),
        )

        self.assertNotIn(attack, response.content.decode())

    def test_a_product_that_is_not_a_package_has_no_builder(self):
        self.assertEqual(self.client.get(update_url(self.rib_eye)).status_code, 404)

    def test_the_list_offers_the_builder_and_names_the_package(self):
        product = self.saved()

        response = self.client.get(address("paquetes"))

        self.assertContains(response, f'href="{CREATE}"')
        self.assertContains(response, "Armar paquete")
        self.assertContains(response, "10 personas")
        self.assertContains(response, f'href="{update_url(product)}"')


class FormCase(Case):
    def setUp(self):
        sign_in_as_panel_admin(self.client)

    def post(self, **changes):
        data = {
            "name": "Rib Eye",
            "category": self.meats.pk,
            "price_per_kg": "230",
            "min_quantity_kg": "0",
            "stock": "0",
            "is_active": "on",
            "image_url": self.rib_eye.image_url,
            **changes,
        }
        return self.client.post(reverse("inventory:update", args=[self.rib_eye.pk]), data)


class ProductFormTests(FormCase):
    def test_a_package_opened_from_the_product_form_goes_to_the_builder(self):
        product = self.saved()

        response = self.client.get(reverse("inventory:update", args=[product.pk]))

        self.assertRedirects(response, update_url(product))

    def test_it_shows_how_full_each_section_is_and_who_is_there(self):
        self.fill("carousel", 2)

        response = self.client.get(reverse("inventory:update", args=[self.rib_eye.pk]))

        self.assertContains(response, "2 de 3")
        self.assertContains(response, "Elegido carousel 0, Elegido carousel 1")

    def test_it_writes_the_sections_she_marked(self):
        self.assertEqual(self.post(portada_shown="1", portada=["new"]).status_code, 302)

        self.assertEqual(packages.sections_of(self.rib_eye), ["new"])

    def test_a_product_without_a_photo_is_not_put_on_the_landing(self):
        response = self.post(name="Otro", image_url="", portada_shown="1", portada=["new"])

        self.assertContains(response, NEEDS_PHOTO)
        self.assertContains(response, NOTE)
        self.rib_eye.refresh_from_db()
        self.assertEqual(self.rib_eye.name, "Rib Eye")
        self.assertEqual(packages.sections_of(self.rib_eye), [])

    def test_without_the_landing_block_it_keeps_its_picks(self):
        packages.save_picks(self.rib_eye, ["popular"])

        self.assertEqual(self.post().status_code, 302)

        self.assertEqual(packages.sections_of(self.rib_eye), ["popular"])

    def test_a_full_section_saves_nothing_of_the_product(self):
        self.fill("carousel", 3)

        response = self.post(name="Otro", portada_shown="1", portada=["carousel"])

        self.assertContains(response, "ya tiene 3 productos")
        self.rib_eye.refresh_from_db()
        self.assertEqual(self.rib_eye.name, "Rib Eye")
        self.assertEqual(LandingPick.objects.filter(product=self.rib_eye).count(), 0)

    def test_a_new_product_in_a_full_section_is_not_created(self):
        self.fill("carousel", 3)

        response = self.client.post(
            reverse("inventory:create"),
            {
                "name": "Nuevo",
                "category": self.meats.pk,
                "price_per_kg": "10",
                "min_quantity_kg": "0",
                "stock": "2",
                "image_url": PHOTO,
                "portada_shown": "1",
                "portada": ["carousel"],
            },
        )

        self.assertContains(response, "ya tiene 3 productos")
        self.assertFalse(Product.objects.filter(name="Nuevo").exists())

    def test_a_product_that_left_the_store_still_holds_its_place_and_says_so(self):
        packages.save_picks(self.rib_eye, ["popular"])
        Product.objects.filter(pk=self.rib_eye.pk).update(is_active=False)

        html = self.client.get(reverse("inventory:create")).content.decode()

        self.assertIn("Rib Eye (desactivado)", html)


class DeleteTests(Case):
    """A product that a package brings is not deleted from under it, and she is told which."""

    def setUp(self):
        sign_in_as_panel_admin(self.client)
        self.package = self.saved()
        self.url = reverse("inventory:delete", args=[self.rib_eye.pk])

    def test_the_page_names_the_packages_before_she_decides(self):
        html = " ".join(self.client.get(self.url).content.decode().split())

        self.assertIn("Este producto va dentro de Paquete Uno, así que", html)
        self.assertIn("Ese paquete deja de venderse hasta que lo cambies por otro.", html)
        self.assertIn("Sí, desactivar", html)
        self.assertNotIn("Esta acción no se puede deshacer", html)

        self.saved("Paquete Dos")
        html = " ".join(self.client.get(self.url).content.decode().split())
        self.assertIn("Este producto va dentro de Paquete Dos, Paquete Uno, así que", html)
        self.assertIn("Esos paquetes dejan de venderse", html)

    def test_it_is_deactivated_and_the_message_gives_the_real_reason(self):
        response = self.client.post(self.url, follow=True)

        self.rib_eye.refresh_from_db()
        self.assertFalse(self.rib_eye.is_active)
        self.assertContains(response, "va dentro de Paquete Uno, así que se desactivó")
        self.assertNotContains(response, "tiene pedidos registrados")

    def test_a_package_without_orders_goes_with_its_contents_and_its_places(self):
        Product.objects.filter(pk=self.package.pk).update(image_url=PHOTO)
        self.package.refresh_from_db()
        packages.save_picks(self.package, ["carousel"])

        self.client.post(reverse("inventory:delete", args=[self.package.pk]))

        self.assertFalse(Product.objects.filter(pk=self.package.pk).exists())
        self.assertEqual((PackageItem.objects.count(), LandingPick.objects.count()), (0, 0))
        self.assertTrue(Product.objects.filter(pk=self.rib_eye.pk, is_active=True).exists())


class AdminDeleteTests(Case):
    """The Django admin does not delete a cut from under a package: it names the line and stops."""

    def test_a_cut_of_a_package_is_neither_deleted_nor_hidden(self):
        self.client.force_login(get_user_model().objects.create_superuser("admin"))
        self.saved()
        url = reverse("admin:inventory_product_delete", args=[self.rib_eye.pk])

        response = self.client.post(url, {"post": "yes"})

        self.assertContains(response, "1.5 kg Rib Eye")
        self.rib_eye.refresh_from_db()
        self.assertTrue(self.rib_eye.is_active)


class UnitOfACutTests(FormCase):
    """A package counts each cut in the unit of its stock, so that unit holds while it brings it."""

    def error(self, response):
        return response.context["product_form"].errors.get("price_unit", [])

    def test_a_cut_of_a_package_keeps_its_unit_and_she_is_told_why(self):
        self.saved()

        response = self.post(price_unit="piece")

        self.assertEqual(
            self.error(response),
            [
                "Va dentro de Paquete Uno, que lo cuenta por kilo. "
                "Quítalo de ahí antes de cambiar cómo se vende."
            ],
        )
        self.rib_eye.refresh_from_db()
        self.assertEqual((self.rib_eye.price_unit, self.rib_eye.stock_unit), ("kg", "kg"))

    def test_a_product_by_the_piece_does_not_turn_into_kilos_either(self):
        self.saved()
        self.rib_eye = self.cheese

        response = self.post(name=self.cheese.name, price_unit="kg", image_url="")

        self.assertIn("que lo cuenta por pieza.", " ".join(self.error(response)))
        self.cheese.refresh_from_db()
        self.assertEqual((self.cheese.price_unit, self.cheese.stock_unit), ("piece", "piece"))

    def test_the_rest_of_its_data_can_change_and_the_unit_too_once_no_package_brings_it(self):
        package = self.saved()
        self.assertEqual(self.post(name="Rib Eye Prime", price_unit="kg").status_code, 302)

        package.delete()
        self.post(price_unit="piece", confirm="1")

        self.rib_eye.refresh_from_db()
        self.assertEqual((self.rib_eye.price_unit, self.rib_eye.stock_unit), ("piece", "piece"))


class DetailTests(Case):
    """The page of a package says what it brings; it has no stock, minimum or cost to show."""

    OF_A_CUT = ("Cantidad mínima", "Existencia", "Registrar una compra", "Especificación de corte")

    def setUp(self):
        sign_in_as_panel_admin(self.client)

    def page(self, product):
        response = self.client.get(reverse("inventory:detail", args=[product.pk]))
        return " ".join(response.content.decode().split())

    def test_a_package_shows_its_contents_and_how_many_today_s_cuts_allow(self):
        Product.objects.filter(pk=self.rib_eye.pk).update(track_stock=True, stock=Decimal("7"))
        Product.objects.filter(pk=self.cheese.pk).update(track_stock=True, stock=Decimal("20"))

        html = self.page(self.saved())

        for text in ("Paquete completo", "1.5 kg", "Rib Eye", "1 pieza", "450 g", "10 personas"):
            self.assertIn(text, html)
        self.assertIn("4 paquetes", html)
        # 1.5 kg at $230 and one cheese at $90.
        self.assertIn("$435.00", html)
        for text in self.OF_A_CUT:
            self.assertNotIn(text, html)

    def test_a_package_whose_cuts_nobody_counts_says_so(self):
        html = self.page(self.saved())

        self.assertIn("Sin límite", html)
        self.assertIn("Sus cortes no llevan conteo de stock.", html)

    def test_a_package_with_a_hidden_cut_says_why_it_is_not_sold(self):
        package = self.saved()
        why = "Ahora no se vende: uno de sus cortes está desactivado o sin stock."
        self.assertNotIn(why, self.page(package))

        Product.objects.filter(pk=self.cheese.pk).update(is_active=False)

        self.assertIn(why, self.page(package))

    def test_a_cut_keeps_its_page(self):
        html = self.page(self.rib_eye)

        for text in self.OF_A_CUT:
            self.assertIn(text, html)
        self.assertNotIn("Qué trae", html)
