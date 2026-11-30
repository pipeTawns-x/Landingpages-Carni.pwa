"""Standard sizes of a product, from the panel: "a piece of 340 g costs $265" (S13).

The admin adds, changes and removes the sizes of a product that is priced per kilo and sold by the
piece. A size is stored as its weight and the step its price rounds to; the price is never stored:
it is the weight times the price per kilo of the product, so changing the kilo price reprices every
size. Every route is admin-only, a POST with the CSRF token, and validates on the server.
"""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from inventory.models import Category, Product
from panel.tests import sign_in_as_panel_admin
from ventas.models import ProductSize


class SizesCase(TestCase):
    fixtures = ["categories.json"]

    def setUp(self):
        self.category = Category.objects.first()
        sign_in_as_panel_admin(self.client)
        self.product = self.create_product("Rib Eye")

    def create_product(self, name, **fields):
        data = {
            "name": name,
            "category": self.category.pk,
            "price_per_kg": "779.00",
            "min_quantity_kg": "0",
            "stock": "5",
            "is_active": "on",
            "sells_by_piece": "on",
            "avg_piece_weight_kg": "0.34",
            **fields,
        }
        self.client.post(reverse("inventory:create"), data)
        return Product.objects.get(name=name)

    def add_url(self, product=None):
        return reverse("inventory:size_add", args=[(product or self.product).pk])

    def add(self, product=None, **fields):
        data = {"grams": "340", "rounding_step": "1.00", **fields}
        return self.client.post(self.add_url(product), data, follow=True)

    def said(self, response):
        return [str(message) for message in response.context["messages"]]

    def sizes(self, product=None):
        return list(ProductSize.objects.filter(product=product or self.product))


class AddSizeTests(SizesCase):
    def test_a_size_is_stored_as_weight_and_rounding_step_and_the_page_comes_back(self):
        response = self.add()

        self.assertRedirects(response, reverse("inventory:update", args=[self.product.pk]))
        [size] = self.sizes()
        self.assertEqual(
            (size.grams, size.rounding_step, size.is_active), (340, Decimal("1.00"), True)
        )

    def test_the_price_is_the_weight_times_the_kilo_price_at_the_step(self):
        self.add(grams="340", rounding_step="1.00")
        self.add(grams="500", rounding_step="0.01")

        rows = self.client.get(reverse("inventory:update", args=[self.product.pk])).context["sizes"]

        self.assertEqual(
            [(r["grams"], r["price"]) for r in rows],
            [(340, Decimal("265.00")), (500, Decimal("389.50"))],
        )

    def test_the_price_follows_the_kilo_price_of_the_product(self):
        self.add(grams="340", rounding_step="0.01")
        self.product.price_per_kg = Decimal("800.00")
        self.product.save()

        rows = self.client.get(reverse("inventory:update", args=[self.product.pk])).context["sizes"]

        self.assertEqual(rows[0]["price"], Decimal("272.00"))

    def test_a_weight_that_is_not_a_whole_number_of_grams_from_1_to_50000_is_refused(self):
        for grams in ("0", "-5", "50001", "abc", "340.5", ""):
            with self.subTest(grams=grams):
                response = self.add(grams=grams)

                self.assertEqual(self.sizes(), [])
                self.assertTrue(self.said(response))

    def test_a_rounding_step_the_store_does_not_know_is_refused(self):
        response = self.add(rounding_step="0.25")

        self.assertEqual(self.sizes(), [])
        self.assertTrue(self.said(response))

    def test_the_same_weight_twice_is_refused_and_keeps_the_first(self):
        self.add(grams="340", rounding_step="1.00")

        response = self.add(grams="340", rounding_step="0.01")

        [size] = self.sizes()
        self.assertEqual(size.rounding_step, Decimal("1.00"))
        self.assertIn("Ese gramaje ya existe en este producto.", self.said(response))

    def test_a_product_that_is_not_sold_by_piece_takes_no_sizes(self):
        product = self.create_product("Arrachera", sells_by_piece="", avg_piece_weight_kg="")

        response = self.add(product)

        self.assertEqual(self.sizes(product), [])
        self.assertTrue(self.said(response))

    def test_a_product_priced_per_piece_takes_no_sizes(self):
        product = self.create_product("Hamburguesa", price_unit="piece")

        self.add(product)

        self.assertEqual(self.sizes(product), [])

    def test_a_product_that_does_not_exist_is_a_404(self):
        response = self.client.post(reverse("inventory:size_add", args=[99999]), {"grams": "340"})

        self.assertEqual(response.status_code, 404)


class ChangeAndRemoveSizeTests(SizesCase):
    def setUp(self):
        super().setUp()
        self.add(grams="340", rounding_step="1.00")
        self.add(grams="500", rounding_step="1.00")
        self.small, self.large = self.sizes()

    def update(self, size, **fields):
        url = reverse("inventory:size_update", args=[self.product.pk, size.pk])
        return self.client.post(
            url, {"grams": str(size.grams), "rounding_step": "1.00", **fields}, follow=True
        )

    def remove(self, size, product=None):
        url = reverse("inventory:size_delete", args=[(product or self.product).pk, size.pk])
        return self.client.post(url, follow=True)

    def test_the_weight_and_the_step_can_change(self):
        self.update(self.small, grams="350", rounding_step="0.10")

        self.small.refresh_from_db()
        self.assertEqual((self.small.grams, self.small.rounding_step), (350, Decimal("0.10")))

    def test_a_change_keeps_a_size_that_was_switched_off_switched_off(self):
        ProductSize.objects.filter(pk=self.small.pk).update(is_active=False)

        self.update(self.small, grams="350")

        self.small.refresh_from_db()
        self.assertFalse(self.small.is_active)

    def test_a_change_to_the_weight_of_another_size_is_refused(self):
        response = self.update(self.small, grams="500")

        self.small.refresh_from_db()
        self.assertEqual(self.small.grams, 340)
        self.assertIn("Ese gramaje ya existe en este producto.", self.said(response))

    def test_an_invalid_change_changes_nothing(self):
        self.update(self.small, grams="0")
        self.update(self.small, rounding_step="0.25")

        self.small.refresh_from_db()
        self.assertEqual((self.small.grams, self.small.rounding_step), (340, Decimal("1.00")))

    def test_resaving_the_same_weight_is_not_a_duplicate(self):
        response = self.update(self.small, rounding_step="0.50")

        self.small.refresh_from_db()
        self.assertEqual(self.small.rounding_step, Decimal("0.50"))
        self.assertNotIn("Ese gramaje ya existe en este producto.", self.said(response))

    def test_a_size_is_removed(self):
        self.remove(self.small)

        self.assertEqual([s.grams for s in self.sizes()], [500])

    def test_a_size_of_another_product_cannot_be_changed_or_removed_through_this_one(self):
        other = self.create_product("Costilla")
        self.add(other, grams="400")
        [foreign] = self.sizes(other)

        self.assertEqual(self.update(foreign, grams="450").status_code, 404)
        self.assertEqual(self.remove(foreign).status_code, 404)

        foreign.refresh_from_db()
        self.assertEqual(foreign.grams, 400)

    def test_a_size_that_is_not_there_is_a_404(self):
        for name in ("inventory:size_update", "inventory:size_delete"):
            with self.subTest(name=name):
                response = self.client.post(
                    reverse(name, args=[self.product.pk, 99999]), {"grams": "1"}
                )

                self.assertEqual(response.status_code, 404)


class SizesInTheProductFormTests(SizesCase):
    def context(self, product=None):
        return self.client.get(
            reverse("inventory:update", args=[(product or self.product).pk])
        ).context

    def test_the_form_gets_the_sizes_lightest_first_with_everything_the_block_needs(self):
        self.add(grams="500", rounding_step="0.50")
        self.add(grams="340", rounding_step="1.00")

        context = self.context()

        self.assertTrue(context["sizes_enabled"])
        self.assertEqual([row["grams"] for row in context["sizes"]], [340, 500])
        first = context["sizes"][0]
        self.assertEqual(
            set(first),
            {
                "id",
                "grams",
                "weight_kg",
                "rounding_step",
                "price",
                "label",
                "fixed_price",
                "price_is_fixed",
                "is_active",
                "update_url",
                "delete_url",
            },
        )
        self.assertEqual(first["weight_kg"], Decimal("0.340"))
        self.assertEqual(
            first["update_url"],
            reverse("inventory:size_update", args=[self.product.pk, first["id"]]),
        )
        self.assertEqual(
            first["delete_url"],
            reverse("inventory:size_delete", args=[self.product.pk, first["id"]]),
        )
        self.assertEqual(context["size_add_url"], self.add_url())
        self.assertEqual(
            context["size_rounding_choices"],
            [
                ("0.01", "Al centavo"),
                ("0.10", "A 10 centavos"),
                ("0.50", "A 50 centavos"),
                ("1.00", "Al peso"),
            ],
        )

    def test_a_product_that_cannot_have_sizes_says_so_and_lists_none(self):
        product = self.create_product("Arrachera", sells_by_piece="", avg_piece_weight_kg="")

        context = self.context(product)

        self.assertFalse(context["sizes_enabled"])
        self.assertEqual(context["sizes"], [])

    def test_the_create_page_has_no_sizes_block_yet(self):
        context = self.client.get(reverse("inventory:create")).context

        self.assertFalse(context["sizes_enabled"])
        self.assertEqual(context["sizes"], [])


class SizesAreAdminOnlyTests(SizesCase):
    def setUp(self):
        super().setUp()
        self.add()
        [self.size] = self.sizes()

    def routes(self):
        return [
            reverse("inventory:size_add", args=[self.product.pk]),
            reverse("inventory:size_update", args=[self.product.pk, self.size.pk]),
            reverse("inventory:size_delete", args=[self.product.pk, self.size.pk]),
        ]

    def test_a_visitor_and_a_customer_are_sent_to_the_access_bridge_and_nothing_changes(self):
        customer = Client()
        customer.force_login(get_user_model().objects.create_user("a-customer"))
        for client in (Client(), customer):
            for url in self.routes():
                with self.subTest(url=url):
                    response = client.post(url, {"grams": "999", "rounding_step": "0.01"})

                    self.assertRedirects(
                        response, reverse("panel:acceso"), fetch_redirect_response=False
                    )
        [size] = self.sizes()
        self.assertEqual((size.grams, size.rounding_step), (340, Decimal("1.00")))

    def test_the_routes_refuse_a_get(self):
        for url in self.routes():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 405)

    def test_a_post_without_the_csrf_token_is_refused(self):
        strict = Client(enforce_csrf_checks=True)
        sign_in_as_panel_admin(strict)

        for url in self.routes():
            with self.subTest(url=url):
                self.assertEqual(
                    strict.post(url, {"grams": "999", "rounding_step": "0.01"}).status_code, 403
                )
        self.assertEqual([s.grams for s in self.sizes()], [340])


class FixedPriceAndLabelTests(SizesCase):
    """The sister gives a piece of a weight at a price ("una pieza en tal precio y en tal peso")."""

    def rows(self):
        return self.client.get(reverse("inventory:update", args=[self.product.pk])).context["sizes"]

    def test_a_size_keeps_its_label_and_the_price_typed_for_it(self):
        self.add(grams="500", label="  Medio kilo  ", fixed_price="350.00")

        [size] = self.sizes()
        self.assertEqual((size.label, size.fixed_price), ("Medio kilo", Decimal("350.00")))

    def test_the_context_shows_the_fixed_price_and_it_does_not_follow_the_kilo_price(self):
        self.add(grams="500", label="Medio kilo", fixed_price="350.00")
        self.product.price_per_kg = Decimal("900.00")
        self.product.save()

        [row] = self.rows()

        self.assertEqual(
            (row["label"], row["fixed_price"], row["price"], row["price_is_fixed"]),
            ("Medio kilo", Decimal("350.00"), Decimal("350.00"), True),
        )

    def test_without_a_fixed_price_the_size_is_derived_and_says_so(self):
        self.add(grams="340", rounding_step="1.00", label="", fixed_price="")

        [size] = self.sizes()
        [row] = self.rows()

        self.assertEqual((size.label, size.fixed_price), (None, None))
        self.assertEqual(
            (row["label"], row["fixed_price"], row["price"], row["price_is_fixed"]),
            (None, None, Decimal("265.00"), False),
        )

    def test_a_price_that_is_not_a_positive_amount_with_two_decimals_is_refused(self):
        for price in (
            "0",
            "0.00",
            "-1",
            "350.005",
            "abc",
            "NaN",
            "Infinity",
            "1e3",
            "100000000",
            "350,50",
            "1,2,3",
            "1,25",
            "1,2500.00",
            ",350",
            "350,",
            "1,000,000,000",
            "٣٥٠",  # Arabic-Indic digits: Decimal() reads them, a price must not
            "３５０",  # full-width digits
            "350.٥٠",
        ):
            with self.subTest(price=price):
                response = self.add(grams="500", fixed_price=price)

                self.assertEqual(self.sizes(), [])
                self.assertTrue(self.said(response))

    def test_a_comma_is_only_a_thousands_separator_never_a_decimal_point(self):
        for typed, stored in (
            ("1,250.00", "1250.00"),
            ("1,250", "1250.00"),
            ("12,345.5", "12345.50"),
        ):
            with self.subTest(typed=typed):
                ProductSize.objects.all().delete()

                self.add(grams="500", fixed_price=typed)

                self.assertEqual([s.fixed_price for s in self.sizes()], [Decimal(stored)])

    def test_a_refused_price_says_to_use_a_decimal_point(self):
        response = self.add(grams="500", fixed_price="350,50")

        self.assertTrue(any("punto decimal" in message for message in self.said(response)))

    def test_a_label_of_more_than_40_characters_is_refused(self):
        self.add(grams="500", label="x" * 41)
        self.assertEqual(self.sizes(), [])

        self.add(grams="500", label="x" * 40)
        self.assertEqual(len(self.sizes()), 1)

    def test_a_label_of_only_spaces_is_no_label(self):
        self.add(grams="500", label="   ")

        self.assertIsNone(self.sizes()[0].label)

    def test_the_price_and_the_label_can_be_changed_and_cleared(self):
        self.add(grams="500", label="Medio kilo", fixed_price="350.00")
        [size] = self.sizes()
        url = reverse("inventory:size_update", args=[self.product.pk, size.pk])

        self.client.post(
            url,
            {"grams": "500", "rounding_step": "1.00", "fixed_price": "360.50", "label": "Chico"},
        )
        size.refresh_from_db()
        self.assertEqual((size.label, size.fixed_price), ("Chico", Decimal("360.50")))

        self.client.post(
            url, {"grams": "500", "rounding_step": "1.00", "fixed_price": "", "label": ""}
        )
        size.refresh_from_db()
        self.assertEqual((size.label, size.fixed_price), (None, None))

    def test_an_invalid_price_on_a_change_changes_nothing(self):
        self.add(grams="500", label="Medio kilo", fixed_price="350.00")
        [size] = self.sizes()
        url = reverse("inventory:size_update", args=[self.product.pk, size.pk])

        self.client.post(
            url, {"grams": "400", "rounding_step": "0.01", "fixed_price": "-5", "label": "Otro"}
        )

        size.refresh_from_db()
        self.assertEqual(
            (size.grams, size.label, size.fixed_price), (500, "Medio kilo", Decimal("350.00"))
        )
