"""Tests for the inventory app: the price helper, the panel views and their routes,
the services that hold the catalogue rules and the read-only mirrors of Supabase
tables.

They run on SQLite through config.settings_test. `Category`, `Product`,
`OrderItem` and `Favorite` are unmanaged mirrors of Supabase tables, so
config.test_runner builds their tables for the test database. The last two
refuse writes from Django, so the tests add their rows with raw SQL, the way
Supabase does in production.

The views are the products section of the panel, so only a panel admin gets in.
Their tests sign in the way a real admin does, through the Supabase handoff
(`sign_in_as_panel_admin`), and skip nothing of the guard. The Django admin site
is not the panel: its tests sign in as a superuser.
"""

import re
import uuid
from decimal import Decimal
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection
from django.test import Client, SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils.html import strip_tags

from inventory import services
from inventory.forms import CutSpecForm, ProductForm
from inventory.models import (
    Category,
    CutSpec,
    Favorite,
    OrderItem,
    Product,
    Promotion,
    ReadOnlyModelError,
    price_equivalents,
    price_per_kg_from,
    price_per_lb_for,
    store_image_url,
)
from panel.test_frame import anchors, current_links
from panel.tests import hand_off, insert_profile, sign_in_as_panel_admin
from ventas.models import StockMovement

# What every title of the panel ends with.
PANEL_TITLE = "Panel · Carnicería El Señor de La Misericordia"


def make_product(name="Rib Eye", **fields):
    """Create a product in the first fixture category."""
    fields.setdefault("price_per_kg", Decimal("549.00"))
    return Product.objects.create(category=Category.objects.first(), name=name, **fields)


def levels_and_texts(response):
    """Return the (level, text) pairs of the messages the request queued."""
    return [(message.level_tag, str(message)) for message in get_messages(response.wsgi_request)]


def insert_order_item(product):
    """Add an order line the way Supabase does: the mirrors refuse writes from Django."""
    with connection.cursor() as cursor:
        cursor.execute("INSERT INTO order_items (product_id) VALUES (%s)", [product.pk])


def insert_favorite(product):
    """Add the product to a new customer's favorites, again with raw SQL."""
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO favorites (user_id, product_id) VALUES (%s, %s)",
            [uuid.uuid4().hex, product.pk],
        )


def refuse_delete_like_restrict():
    """Make `Product.delete()` fail the way `ON DELETE RESTRICT` does when an order shows up.

    The test database builds the mirrored tables without foreign keys, so the
    refusal Postgres gives a delete that races with a new order cannot happen
    for real here: it is raised by hand, which is what the service has to survive.
    """
    return mock.patch.object(
        Product, "delete", side_effect=IntegrityError("violates foreign key constraint")
    )


class PricePerLbForTests(SimpleTestCase):
    def test_converts_a_round_price(self):
        self.assertEqual(price_per_lb_for(Decimal("100.00")), Decimal("45.36"))

    def test_rounds_to_cents(self):
        # 549.00 * 0.45359237 = 249.0222...
        self.assertEqual(price_per_lb_for(Decimal("549.00")), Decimal("249.02"))

    def test_rounds_half_up_not_half_even(self):
        # 500000.00 * 0.45359237 is exactly 226796.185: half up gives .19, half even .18.
        self.assertEqual(price_per_lb_for(Decimal("500000.00")), Decimal("226796.19"))

    def test_uses_the_exact_pound_of_the_rest_of_the_module(self):
        # 453.59 typed per pound is 999.99 per kilo, and 999.99 per kilo shows 453.59 per pound
        # again (with 0.4536 it came back as 453.60: the drift GGA found).
        per_kg = price_per_kg_from(Decimal("453.59"), "lb")

        self.assertEqual(per_kg, Decimal("999.99"))
        self.assertEqual(price_per_lb_for(per_kg), Decimal("453.59"))
        self.assertEqual(price_per_lb_for(per_kg), price_equivalents(per_kg)["lb"])


class PromotionPriceTests(SimpleTestCase):
    def test_a_percent_rounds_half_up_like_the_sql(self):
        # 10.00 * 0.9585 is exactly 9.585: half up gives 9.59, half even 9.58.
        promo = Promotion(kind="percent", value=Decimal("4.15"))

        self.assertEqual(promo.price_for(Decimal("10.00")), Decimal("9.59"))

    def test_a_percent_that_lands_on_a_cent_is_unchanged(self):
        promo = Promotion(kind="percent", value=Decimal("10"))

        self.assertEqual(promo.price_for(Decimal("200.00")), Decimal("180.00"))

    def test_returns_a_decimal_with_two_places(self):
        result = price_per_lb_for(Decimal("100.00"))

        self.assertIsInstance(result, Decimal)
        self.assertEqual(result.as_tuple().exponent, -2)


class ProductSaveTests(TestCase):
    fixtures = ["categories.json"]

    def test_save_derives_price_per_lb_from_price_per_kg(self):
        product = Product.objects.create(
            category=Category.objects.first(),
            name="Rib Eye",
            price_per_kg=Decimal("549.00"),
        )

        product.refresh_from_db()
        self.assertEqual(product.price_per_lb, Decimal("249.02"))


class ProductUpdateSpecTests(TestCase):
    """The cut spec that the edit page creates, or deliberately leaves alone."""

    fixtures = ["categories.json"]

    @classmethod
    def setUpTestData(cls):
        cls.product = Product.objects.create(
            category=Category.objects.first(),
            name="Rib Eye",
            price_per_kg=Decimal("549.00"),
            stock=12,
        )

    def setUp(self):
        self.url = reverse("inventory:update", args=[self.product.pk])
        self.detail_url = reverse("inventory:detail", args=[self.product.pk])
        sign_in_as_panel_admin(self.client)

    def post_data(self, **spec_fields):
        """Return POST data that keeps the product as it is, plus the given spec fields.

        The price and the minimum quantity stay the same on purpose: a change
        in either one would stop at the confirmation page instead of saving.
        """
        return {
            "name": self.product.name,
            "category": self.product.category_id,
            "price_per_kg": str(self.product.price_per_kg),
            "min_quantity_kg": "0",
            "stock": str(self.product.stock),
            "is_active": "on",
            **spec_fields,
        }

    def test_a_spec_with_a_single_zero_value_is_saved(self):
        # Decimal("0") is falsy, so an any(values) check took a spec made of
        # zeros for an empty one and silently skipped it.
        response = self.client.post(self.url, self.post_data(avg_piece_weight_kg="0"))

        self.assertRedirects(response, self.detail_url)
        spec = CutSpec.objects.get(product=self.product)
        self.assertEqual(spec.avg_piece_weight_kg, Decimal("0"))

    def test_a_spec_where_every_number_is_zero_is_saved(self):
        spec_fields = {
            "avg_piece_weight_kg": "0",
            "thickness_min_in": "0",
            "thickness_max_in": "0",
            "thickness_default_in": "0",
        }

        response = self.client.post(self.url, self.post_data(**spec_fields))

        self.assertRedirects(response, self.detail_url)
        spec = CutSpec.objects.get(product=self.product)
        self.assertEqual(spec.thickness_max_in, Decimal("0"))

    def test_an_untouched_empty_spec_form_does_not_create_a_spec(self):
        response = self.client.post(self.url, self.post_data())

        self.assertRedirects(response, self.detail_url)
        self.assertFalse(CutSpec.objects.exists())

    def test_opening_the_edit_page_writes_nothing(self):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(CutSpec.objects.exists())
        statements = [query["sql"].lstrip().upper() for query in queries.captured_queries]
        writes = [sql for sql in statements if sql.startswith(("INSERT", "UPDATE", "DELETE"))]
        self.assertEqual(writes, [])


class ProductCreateTests(TestCase):
    """The create page and the cut spec it stores only when staff filled one in."""

    fixtures = ["categories.json"]

    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.first()

    def setUp(self):
        self.url = reverse("inventory:create")
        sign_in_as_panel_admin(self.client)

    def post_data(self, **spec_fields):
        return {
            "name": "Arrachera",
            "category": self.category.pk,
            "price_per_kg": "320.00",
            "min_quantity_kg": "0",
            "stock": "5",
            "is_active": "on",
            **spec_fields,
        }

    def test_a_product_without_spec_data_is_created_without_a_spec(self):
        response = self.client.post(self.url, self.post_data())

        product = Product.objects.get(name="Arrachera")
        self.assertRedirects(response, reverse("inventory:detail", args=[product.pk]))
        self.assertEqual(product.price_per_lb, Decimal("145.15"))
        self.assertFalse(CutSpec.objects.exists())

    def test_a_product_with_a_spec_value_is_created_with_its_spec(self):
        self.client.post(self.url, self.post_data(supplier="Rancho Sur"))

        product = Product.objects.get(name="Arrachera")
        self.assertEqual(CutSpec.objects.get(product=product).supplier, "Rancho Sur")

    def test_a_spec_made_of_a_zero_is_created_too(self):
        self.client.post(self.url, self.post_data(avg_piece_weight_kg="0"))

        product = Product.objects.get(name="Arrachera")
        self.assertEqual(CutSpec.objects.get(product=product).avg_piece_weight_kg, Decimal("0"))

    def test_an_invalid_form_saves_nothing(self):
        response = self.client.post(self.url, self.post_data(price_per_kg="0"))

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Product.objects.exists())


class ProductUpdateConfirmationTests(TestCase):
    """A new price or minimum quantity stops at a confirmation page before it is saved."""

    fixtures = ["categories.json"]

    @classmethod
    def setUpTestData(cls):
        cls.product = Product.objects.create(
            category=Category.objects.first(),
            name="Rib Eye",
            price_per_kg=Decimal("549.00"),
            stock=12,
        )

    def setUp(self):
        self.url = reverse("inventory:update", args=[self.product.pk])
        self.detail_url = reverse("inventory:detail", args=[self.product.pk])
        sign_in_as_panel_admin(self.client)

    def post_data(self, **overrides):
        """Return POST data that keeps the product as it is, except for the overrides."""
        return {
            "name": self.product.name,
            "category": self.product.category_id,
            "price_per_kg": "549.00",
            "min_quantity_kg": "0",
            "stock": str(self.product.stock),
            "is_active": "on",
            **overrides,
        }

    def stored_product(self):
        return Product.objects.get(pk=self.product.pk)

    def test_a_new_price_stops_at_the_confirmation_page(self):
        response = self.client.post(self.url, self.post_data(price_per_kg="600.00"))

        self.assertTemplateUsed(response, "inventory/product_confirm_price_change.html")
        self.assertTrue(response.context["price_changed"])
        self.assertFalse(response.context["min_quantity_changed"])
        self.assertEqual(response.context["old_price_per_kg"], Decimal("549.00"))
        self.assertEqual(response.context["new_price_per_kg"], Decimal("600.00"))
        self.assertEqual(self.stored_product().price_per_kg, Decimal("549.00"))

    def test_a_new_selling_unit_stops_at_the_confirmation_page(self):
        response = self.client.post(self.url, self.post_data(price_unit="piece"))

        self.assertTemplateUsed(response, "inventory/product_confirm_price_change.html")
        self.assertTrue(response.context["unit_changed"])
        self.assertContains(response, "Por kilo")
        self.assertContains(response, "Por pieza")
        self.assertEqual(self.stored_product().price_unit, "kg")

    def test_a_new_minimum_quantity_stops_at_the_confirmation_page(self):
        response = self.client.post(self.url, self.post_data(min_quantity_kg="0.250"))

        self.assertTemplateUsed(response, "inventory/product_confirm_price_change.html")
        self.assertFalse(response.context["price_changed"])
        self.assertTrue(response.context["min_quantity_changed"])
        self.assertEqual(response.context["old_min_quantity_kg"], Decimal("0"))
        self.assertEqual(response.context["new_min_quantity_kg"], Decimal("0.250"))
        self.assertEqual(self.stored_product().min_quantity_kg, Decimal("0"))

    def test_the_confirmation_page_carries_the_submitted_fields_forward(self):
        data = self.post_data(price_per_kg="600.00", csrfmiddlewaretoken="token", confirm="0")

        response = self.client.post(self.url, data)

        # The token and the confirm flag are rebuilt by the template, the rest
        # travels as hidden inputs so the second submit repeats the same edit.
        expected = {
            key: str(value)
            for key, value in data.items()
            if key not in ("csrfmiddlewaretoken", "confirm")
        }
        self.assertEqual(response.context["hidden_fields"], list(expected.items()))

    def test_confirming_saves_the_change(self):
        response = self.client.post(self.url, self.post_data(price_per_kg="600.00", confirm="1"))

        self.assertRedirects(response, self.detail_url)
        stored = self.stored_product()
        self.assertEqual(stored.price_per_kg, Decimal("600.00"))
        self.assertEqual(stored.price_per_lb, Decimal("272.16"))
        messages = [str(message) for message in get_messages(response.wsgi_request)]
        self.assertEqual(messages, ['Producto "Rib Eye" actualizado correctamente.'])

    def test_changing_something_else_saves_without_confirmation(self):
        response = self.client.post(self.url, self.post_data(stock="20"))

        self.assertRedirects(response, self.detail_url)
        self.assertEqual(self.stored_product().stock, 20)

    def test_the_same_price_written_differently_is_not_a_change(self):
        # 549 and 549.00 are the same number, so nothing needs confirming.
        response = self.client.post(self.url, self.post_data(price_per_kg="549"))

        self.assertRedirects(response, self.detail_url)


class ProductDeleteViewTests(TestCase):
    """A product with orders is deactivated, any other one is deleted."""

    fixtures = ["categories.json"]

    def setUp(self):
        self.product = make_product()
        self.url = reverse("inventory:delete", args=[self.product.pk])
        self.list_url = reverse("inventory:list")
        sign_in_as_panel_admin(self.client)

    def test_the_confirmation_page_counts_the_orders_and_the_favorites(self):
        insert_order_item(self.product)
        insert_order_item(self.product)
        insert_favorite(self.product)

        response = self.client.get(self.url)

        self.assertEqual(response.context["order_count"], 2)
        self.assertEqual(response.context["favorite_count"], 1)
        self.assertContains(response, "no se va a eliminar")

    def test_the_confirmation_page_warns_about_the_favorites_that_will_go(self):
        insert_favorite(self.product)

        response = self.client.get(self.url)

        self.assertEqual(response.context["order_count"], 0)
        # The number sits in its own <span>, so the text is read without the tags.
        text = " ".join(strip_tags(response.content.decode()).split())
        self.assertIn("saldrá de 1 lista", text)
        self.assertNotIn("listas", text)

    def test_a_product_without_orders_is_deleted(self):
        response = self.client.post(self.url)

        self.assertRedirects(response, self.list_url)
        self.assertFalse(Product.objects.filter(pk=self.product.pk).exists())
        self.assertEqual(
            levels_and_texts(response),
            [("success", '"Rib Eye" se eliminó correctamente.')],
        )

    def test_the_message_says_how_many_favorite_lists_lost_the_product(self):
        insert_favorite(self.product)
        insert_favorite(self.product)

        response = self.client.post(self.url)

        self.assertEqual(
            levels_and_texts(response),
            [
                (
                    "success",
                    '"Rib Eye" se eliminó correctamente. '
                    "También se quitó de 2 listas de favoritos.",
                )
            ],
        )

    def test_the_message_uses_the_singular_for_a_single_favorite_list(self):
        insert_favorite(self.product)

        response = self.client.post(self.url)

        self.assertEqual(
            levels_and_texts(response),
            [
                (
                    "success",
                    '"Rib Eye" se eliminó correctamente. También se quitó de 1 lista de favoritos.',
                )
            ],
        )

    def test_a_product_with_orders_is_deactivated_instead_of_deleted(self):
        insert_order_item(self.product)

        response = self.client.post(self.url)

        self.assertRedirects(response, self.list_url)
        self.product.refresh_from_db()
        self.assertFalse(self.product.is_active)
        self.assertEqual(
            levels_and_texts(response),
            [
                (
                    "warning",
                    '"Rib Eye" tiene pedidos registrados, así que se desactivó '
                    "en lugar de eliminarse para conservar el historial.",
                )
            ],
        )

    def test_an_order_that_arrives_during_the_delete_deactivates_the_product_without_a_500(self):
        with refuse_delete_like_restrict():
            response = self.client.post(self.url)

        self.assertRedirects(response, self.list_url)
        self.product.refresh_from_db()
        self.assertFalse(self.product.is_active)
        self.assertEqual(
            levels_and_texts(response),
            [
                (
                    "warning",
                    '"Rib Eye" tiene pedidos registrados, así que se desactivó '
                    "en lugar de eliminarse para conservar el historial.",
                )
            ],
        )

    def test_an_anonymous_user_cannot_delete_a_product(self):
        self.client.logout()

        response = self.client.post(self.url)

        self.assertRedirects(response, reverse("panel:acceso"), fetch_redirect_response=False)
        self.product.refresh_from_db()
        self.assertTrue(self.product.is_active)


class ProductListPaginationTests(TestCase):
    fixtures = ["categories.json"]

    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.first()
        products = []
        for i in range(1, 501):
            price_per_kg = Decimal("100.00") + i
            products.append(
                Product(
                    category=cls.category,
                    name=f"Producto {i:03d}",
                    price_per_kg=price_per_kg,
                    # bulk_create() skips save(), which is what normally
                    # derives price_per_lb, so it is computed here.
                    price_per_lb=price_per_lb_for(price_per_kg),
                    stock=i % 40,
                )
            )
        Product.objects.bulk_create(products)

    def setUp(self):
        self.url = reverse("inventory:list")
        sign_in_as_panel_admin(self.client)

    def test_anonymous_user_is_redirected_to_the_access_bridge(self):
        self.client.logout()

        response = self.client.get(self.url)

        self.assertRedirects(response, reverse("panel:acceso"), fetch_redirect_response=False)

    def test_first_page_has_20_of_500_products(self):
        response = self.client.get(self.url)

        page = response.context["page_obj"]
        self.assertEqual(len(response.context["products"]), 20)
        self.assertEqual(page.number, 1)
        self.assertEqual(page.paginator.count, 500)
        self.assertEqual(page.paginator.num_pages, 25)
        self.assertContains(response, "Producto 001")
        self.assertContains(response, "Producto 020")
        self.assertNotContains(response, "Producto 021")

    def test_shows_the_range_and_the_page_number(self):
        response = self.client.get(self.url, {"page": 2})

        self.assertContains(response, "Mostrando 21–40 de 500 productos")
        self.assertContains(response, 'Página <span class="font-semibold text-text">2</span> de 25')

    def test_last_page_has_the_remaining_rows(self):
        response = self.client.get(self.url, {"page": 25})

        page = response.context["page_obj"]
        self.assertEqual(len(response.context["products"]), 20)
        self.assertEqual(page.number, 25)
        self.assertContains(response, "Producto 500")

    def test_a_page_out_of_range_falls_back_to_the_last_page(self):
        # Past the end, zero and negative all land on the last page.
        for page in ("999", "0", "-1"):
            with self.subTest(page=page):
                response = self.client.get(self.url, {"page": page})

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["page_obj"].number, 25)

    def test_a_non_numeric_page_falls_back_to_the_first_page(self):
        response = self.client.get(self.url, {"page": "abc"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page_obj"].number, 1)

    def test_a_category_that_is_not_a_plain_number_is_ignored(self):
        # "²" passes str.isdigit() but int("²") raises ValueError, so the view
        # has to test with isdecimal(). Both values must show the whole list.
        for value in ("²", "abc"):
            with self.subTest(category=value):
                response = self.client.get(self.url, {"category": value})

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["selected_category"], "")
                self.assertEqual(response.context["page_obj"].paginator.count, 500)

    def pagination(self, response):
        """Return the HTML of the pagination nav of a response."""
        html = response.content.decode()
        return re.search(r'<nav aria-label="Paginación de productos".*?</nav>', html, re.S).group(0)

    def test_a_link_only_appears_where_there_is_a_page_to_go_to(self):
        # Where there is none the control stays in place, switched off (aria-disabled).
        first = self.pagination(self.client.get(self.url))
        self.assertEqual([a["href"] for a in anchors(first)], ["?page=2"])
        self.assertEqual(first.count('aria-disabled="true"'), 1)

        middle = self.pagination(self.client.get(self.url, {"page": 2}))
        self.assertEqual([a["href"] for a in anchors(middle)], ["?page=1", "?page=3"])
        self.assertNotIn("aria-disabled", middle)

        last = self.pagination(self.client.get(self.url, {"page": 25}))
        self.assertEqual([a["href"] for a in anchors(last)], ["?page=24"])
        self.assertEqual(last.count('aria-disabled="true"'), 1)

    def test_search_and_category_survive_a_page_change(self):
        params = {"q": "Producto", "category": self.category.pk, "page": 2}

        response = self.client.get(self.url, params)

        self.assertEqual(response.context["page_obj"].number, 2)
        # {% querystring %} keeps q and category and only swaps the page.
        base = f"?q=Producto&category={self.category.pk}&page="
        hrefs = [a["href"] for a in anchors(self.pagination(response))]
        self.assertEqual(hrefs, [f"{base}1", f"{base}3"])

    def test_a_short_result_shows_the_summary_with_both_controls_switched_off(self):
        # "Producto 04" matches 040 to 049, so ten products fit on one page.
        response = self.client.get(self.url, {"q": "Producto 04"})

        self.assertContains(response, "Mostrando 1–10 de 10 productos")
        self.assertContains(response, 'Página <span class="font-semibold text-text">1</span> de 1')
        navigation = self.pagination(response)
        self.assertEqual(anchors(navigation), [])
        self.assertEqual(navigation.count('aria-disabled="true"'), 2)

    def test_no_matches_shows_the_empty_state(self):
        response = self.client.get(self.url, {"q": "no existe"})

        self.assertContains(response, "Ningún producto coincide con la búsqueda")
        self.assertNotContains(response, "Mostrando")


class ProductUnitLabelTests(TestCase):
    """What a price is for comes from the price_unit column, not from the name."""

    fixtures = ["categories.json"]

    def test_the_label_reads_price_unit(self):
        pollo = Category.objects.get(slug="pollo")

        for unit, label in (("kg", "kg"), ("piece", "pieza"), ("package", "paquete")):
            with self.subTest(unit=unit):
                self.assertEqual(
                    Product(name="Cualquiera", category=pollo, price_unit=unit).unit_label, label
                )

    def test_the_name_and_the_category_no_longer_decide(self):
        merch = Category.objects.get(slug="merch")

        self.assertEqual(Product(name="Paquete Asador", category=merch).unit_label, "kg")
        self.assertEqual(Product(name="Gorra", category=merch).unit_label, "kg")

    def test_a_new_product_is_priced_per_kilo_by_default(self):
        self.assertEqual(Product().price_unit, "kg")

    def test_the_choices_are_the_ones_of_the_database_check(self):
        self.assertEqual(
            {value for value, _label in Product.PriceUnit.choices}, {"kg", "piece", "package"}
        )
        self.assertEqual(
            [label for _value, label in Product.PriceUnit.choices],
            ["Por kilo", "Por pieza", "Por paquete"],
        )


class ProductSaleModesSyncTests(TestCase):
    """The CHECKs of the table tie stock_unit and sale_modes to price_unit; save() keeps them."""

    fixtures = ["categories.json"]

    def make(self, **fields):
        return Product.objects.create(
            category=Category.objects.first(), name="X", price_per_kg=Decimal("10"), **fields
        )

    def stored(self, product):
        return Product.objects.get(pk=product.pk)

    def test_a_kilo_product_keeps_the_defaults_of_the_table(self):
        product = self.stored(self.make())

        self.assertEqual(product.stock_unit, "kg")
        self.assertEqual(product.sale_modes, ["money", "weight"])

    def test_a_piece_or_package_product_is_counted_and_sold_in_pieces(self):
        for unit in ("piece", "package"):
            with self.subTest(unit=unit):
                product = self.stored(self.make(price_unit=unit))

                self.assertEqual(product.stock_unit, "piece")
                self.assertEqual(product.sale_modes, ["pieces"])

    def test_going_back_to_kilo_restores_money_and_weight(self):
        product = self.make(price_unit="piece")

        product.price_unit = "kg"
        product.save()

        product = self.stored(product)
        self.assertEqual(product.stock_unit, "kg")
        self.assertEqual(product.sale_modes, ["money", "weight"])

    def test_a_kilo_product_that_also_sells_pieces_is_left_alone(self):
        product = self.make(sale_modes=["money", "weight", "pieces"])

        product.name = "Y"
        product.save()

        self.assertEqual(self.stored(product).sale_modes, ["money", "weight", "pieces"])


class PriceEntryConversionTests(SimpleTestCase):
    """The admin types the price per kilo, per pound or per 100 g; the store keeps it per kilo."""

    def convert(self, price, unit):
        return price_per_kg_from(Decimal(price), unit)

    def test_per_kilo_is_kept(self):
        self.assertEqual(self.convert("189.50", "kg"), Decimal("189.50"))

    def test_per_pound_divides_by_the_exact_pound(self):
        # 100 / 0.45359237 = 220.4622...
        self.assertEqual(self.convert("100.00", "lb"), Decimal("220.46"))
        # 85.99 / 0.45359237 = 189.58...
        self.assertEqual(self.convert("85.99", "lb"), Decimal("189.58"))

    def test_per_100_grams_multiplies_by_ten(self):
        self.assertEqual(self.convert("18.95", "g100"), Decimal("189.50"))

    def test_the_result_rounds_half_up_to_cents(self):
        self.assertEqual(self.convert("0.125", "g100"), Decimal("1.25"))
        self.assertEqual(self.convert("0.1255", "g100"), Decimal("1.26"))

    def test_an_unknown_unit_is_refused(self):
        with self.assertRaises(ValueError):
            self.convert("10", "oz")

    def test_the_equivalents_of_a_kilo_price(self):
        self.assertEqual(
            price_equivalents(Decimal("220.46")),
            {"kg": Decimal("220.46"), "lb": Decimal("100.00"), "g100": Decimal("22.05")},
        )


class PriceUnitFormTests(TestCase):
    fixtures = ["categories.json"]

    def data(self, **overrides):
        return {
            "name": "Arrachera",
            "category": Category.objects.first().pk,
            "price_per_kg": "189.50",
            "min_quantity_kg": "0",
            "stock": "5",
            "is_active": "on",
            "price_unit": "kg",
            **overrides,
        }

    def form(self, **overrides):
        return ProductForm(self.data(**overrides))

    def test_the_price_unit_is_a_field_and_the_entry_unit_is_not_a_model_field(self):
        form = ProductForm()

        self.assertIn("price_unit", form.fields)
        self.assertIn("price_entry_unit", form.fields)
        self.assertNotIn("price_entry_unit", ProductForm.Meta.fields)
        self.assertEqual(
            [value for value, _label in form.fields["price_entry_unit"].choices],
            ["kg", "lb", "g100"],
        )
        self.assertEqual(
            [label for _value, label in form.fields["price_entry_unit"].choices],
            ["por kilo", "por libra", "por 100 g"],
        )

    def test_without_an_entry_unit_the_price_is_per_kilo(self):
        form = self.form()

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["price_per_kg"], Decimal("189.50"))

    def test_a_price_per_pound_is_saved_per_kilo(self):
        form = self.form(price_per_kg="85.99", price_entry_unit="lb")

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().price_per_kg, Decimal("189.58"))

    def test_a_price_per_100_grams_is_saved_per_kilo(self):
        form = self.form(price_per_kg="18.95", price_entry_unit="g100")

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().price_per_kg, Decimal("189.50"))

    def test_the_entry_unit_only_means_something_for_a_kilo_product(self):
        form = self.form(price_per_kg="50.00", price_unit="piece", price_entry_unit="g100")

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["price_per_kg"], Decimal("50.00"))

    def test_an_unknown_entry_unit_is_refused(self):
        form = self.form(price_entry_unit="oz")

        self.assertFalse(form.is_valid())
        self.assertIn("price_entry_unit", form.errors)

    def test_an_unknown_price_unit_is_refused(self):
        form = self.form(price_unit="litro")

        self.assertFalse(form.is_valid())
        self.assertIn("price_unit", form.errors)

    def test_a_zero_negative_or_non_numeric_price_is_refused_in_spanish(self):
        cases = {
            "0": "El precio debe ser mayor que cero.",
            "0.00": "El precio debe ser mayor que cero.",
            "-5": "El precio debe ser mayor que cero.",
            "abc": "Escribe el precio como un número, por ejemplo 189.50.",
            "NaN": "Escribe el precio como un número, por ejemplo 189.50.",
            "Infinity": "Escribe el precio como un número, por ejemplo 189.50.",
            "": "Escribe el precio del producto.",
        }
        for unit in ("kg", "lb", "g100"):
            for raw, message in cases.items():
                with self.subTest(unit=unit, price=raw):
                    form = self.form(price_per_kg=raw, price_entry_unit=unit)

                    self.assertFalse(form.is_valid())
                    self.assertEqual(form.errors["price_per_kg"], [message])


class PriceEditPageTests(TestCase):
    """The panel edit page: unit selects, equivalents, and the guards around the price."""

    fixtures = ["categories.json"]

    @classmethod
    def setUpTestData(cls):
        cls.product = Product.objects.create(
            category=Category.objects.first(),
            name="Rib Eye",
            price_per_kg=Decimal("220.46"),
            stock=12,
        )

    def setUp(self):
        self.url = reverse("inventory:update", args=[self.product.pk])
        sign_in_as_panel_admin(self.client)

    def post_data(self, **overrides):
        return {
            "name": "Rib Eye",
            "category": self.product.category_id,
            "price_per_kg": "220.46",
            "price_unit": "kg",
            "min_quantity_kg": "0",
            "stock": "12",
            "is_active": "on",
            **overrides,
        }

    def stored(self):
        return Product.objects.get(pk=self.product.pk)

    def test_the_page_offers_both_selects_with_their_labels(self):
        html = self.client.get(self.url).content.decode()

        self.assertIn('name="price_unit"', html)
        self.assertIn('name="price_entry_unit"', html)
        for label in ("Por kilo", "Por pieza", "Por paquete", "por libra", "por 100 g"):
            self.assertIn(label, html)

    def test_the_page_shows_the_equivalents_of_the_saved_price(self):
        text = " ".join(strip_tags(self.client.get(self.url).content.decode()).split())

        self.assertIn("$220.46 por kg", text)
        self.assertIn("$100.00 por libra", text)
        self.assertIn("$22.05 por 100 g", text)

    def test_a_price_per_pound_goes_through_the_confirmation_as_a_price_per_kilo(self):
        data = self.post_data(price_per_kg="110.00", price_entry_unit="lb")

        response = self.client.post(self.url, data)

        self.assertTemplateUsed(response, "inventory/product_confirm_price_change.html")
        self.assertEqual(response.context["old_price_per_kg"], Decimal("220.46"))
        self.assertEqual(response.context["new_price_per_kg"], Decimal("242.51"))
        self.assertEqual(self.stored().price_per_kg, Decimal("220.46"))

        confirmed = self.client.post(self.url, {**data, "confirm": "1"})

        self.assertRedirects(
            confirmed,
            reverse("inventory:detail", args=[self.product.pk]),
            fetch_redirect_response=False,
        )
        self.assertEqual(self.stored().price_per_kg, Decimal("242.51"))

    def test_the_same_price_typed_in_another_unit_needs_no_confirmation(self):
        response = self.client.post(
            self.url,
            self.post_data(price_per_kg="100.00", price_entry_unit="lb", name="Rib Eye 2"),
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.stored().price_per_kg, Decimal("220.46"))
        self.assertEqual(self.stored().name, "Rib Eye 2")

    def test_without_confirm_nothing_is_saved(self):
        response = self.client.post(
            self.url, self.post_data(price_per_kg="300.00", name="Cambiado")
        )

        self.assertTemplateUsed(response, "inventory/product_confirm_price_change.html")
        stored = self.stored()
        self.assertEqual((stored.price_per_kg, stored.name), (Decimal("220.46"), "Rib Eye"))

    def test_a_price_of_zero_is_refused_even_with_confirm(self):
        response = self.client.post(self.url, self.post_data(price_per_kg="0", confirm="1"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "El precio debe ser mayor que cero.")
        self.assertEqual(self.stored().price_per_kg, Decimal("220.46"))

    def test_a_negative_or_text_price_saves_nothing(self):
        for raw in ("-1", "gratis"):
            with self.subTest(price=raw):
                response = self.client.post(self.url, self.post_data(price_per_kg=raw, confirm="1"))

                self.assertEqual(response.status_code, 200)
                self.assertEqual(self.stored().price_per_kg, Decimal("220.46"))

    def test_changing_the_unit_of_the_price_updates_the_catalogue_unit(self):
        response = self.client.post(self.url, self.post_data(price_unit="piece", confirm="1"))

        self.assertEqual(response.status_code, 302)
        stored = self.stored()
        self.assertEqual((stored.price_unit, stored.unit_label), ("piece", "pieza"))
        self.assertEqual((stored.stock_unit, stored.sale_modes), ("piece", ["pieces"]))

    def test_the_forms_carry_a_csrf_token_and_a_post_without_one_is_refused(self):
        self.assertContains(self.client.get(self.url), "csrfmiddlewaretoken")
        strict = Client(enforce_csrf_checks=True)
        sign_in_as_panel_admin(strict)

        response = strict.post(self.url, self.post_data(price_per_kg="1.00", confirm="1"))

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.stored().price_per_kg, Decimal("220.46"))


class PriceAccessGuardTests(TestCase):
    """Only a panel admin may create, edit or delete a product (and so change a price)."""

    fixtures = ["categories.json"]

    @classmethod
    def setUpTestData(cls):
        cls.product = Product.objects.create(
            category=Category.objects.first(), name="Rib Eye", price_per_kg=Decimal("220.46")
        )

    def urls(self):
        return {
            "create": reverse("inventory:create"),
            "update": reverse("inventory:update", args=[self.product.pk]),
            "delete": reverse("inventory:delete", args=[self.product.pk]),
        }

    def attack(self, client):
        data = {
            "name": "Hackeado",
            "category": self.product.category_id,
            "price_per_kg": "0.01",
            "min_quantity_kg": "0",
            "stock": "1",
            "is_active": "on",
            "price_unit": "kg",
            "confirm": "1",
        }
        return {name: client.post(url, data) for name, url in self.urls().items()}

    def assertUntouched(self):
        self.assertEqual(
            list(Product.objects.values_list("name", "price_per_kg", "is_active")),
            [("Rib Eye", Decimal("220.46"), True)],
        )

    def test_an_anonymous_visitor_is_sent_to_the_bridge(self):
        for name, response in self.attack(self.client).items():
            with self.subTest(route=name):
                self.assertRedirects(
                    response, reverse("panel:acceso"), fetch_redirect_response=False
                )
        self.assertUntouched()

    def test_a_customer_cannot_even_open_a_panel_session(self):
        customer_id = uuid.uuid4()
        insert_profile(customer_id, "customer")

        response = hand_off(self.client, customer_id)

        self.assertEqual(response.status_code, 403)
        for name, response in self.attack(self.client).items():
            with self.subTest(route=name):
                self.assertRedirects(
                    response, reverse("panel:acceso"), fetch_redirect_response=False
                )
        self.assertUntouched()

    def test_an_admin_demoted_to_customer_is_refused_on_the_next_request(self):
        admin_id = sign_in_as_panel_admin(self.client)
        with connection.cursor() as cursor:
            cursor.execute("UPDATE profiles SET role = 'customer' WHERE id = %s", [admin_id.hex])

        for name, response in self.attack(self.client).items():
            with self.subTest(route=name):
                self.assertRedirects(
                    response, reverse("panel:acceso"), fetch_redirect_response=False
                )
        self.assertUntouched()

    def test_a_django_superuser_is_not_a_panel_admin(self):
        self.client.force_login(get_user_model().objects.create_superuser("local"))

        for name, response in self.attack(self.client).items():
            with self.subTest(route=name):
                self.assertEqual(response.status_code, 302)
        self.assertUntouched()


def html_between(html, start, end):
    """Return the part of `html` from the first `start` to the next `end`, both included."""
    first = html.index(start)
    return html[first : html.index(end, first) + len(end)]


def row_text(html, name):
    """Return the text of the table row of the product `name`, with the whitespace squashed."""
    for row in re.findall(r'<tr role="row".*?</tr>', html, flags=re.S):
        if f">{name}</a>" in row:
            return " ".join(strip_tags(row).split())
    raise AssertionError(f"No row for {name!r}")


class ProductListPageTests(TestCase):
    """The list as the redesign drew it (admin-products.html), filled with real products."""

    fixtures = ["categories.json"]

    @classmethod
    def setUpTestData(cls):
        by_slug = {category.slug: category for category in Category.objects.all()}
        cls.pollo = by_slug["pollo"]
        cls.ofertas = by_slug["ofertas"]
        cls.merch = by_slug["merch"]
        make = Product.objects.create
        cls.alas = make(
            category=cls.pollo, name="Alas Adobadas", price_per_kg=Decimal("129.00"), stock=80
        )
        cls.asador = make(
            category=cls.ofertas,
            name="Paquete Asador 4 a 6 Personas",
            price_per_kg=Decimal("1599.00"),
            price_unit="package",
            stock=12,
        )
        cls.carnitas = make(
            category=cls.ofertas, name="Paquete Carnitas por Kilo", price_per_kg=Decimal("389.00")
        )
        cls.gorra = make(
            category=cls.merch,
            name="Gorra Bordada",
            price_per_kg=Decimal("250.00"),
            price_unit="piece",
            stock=40,
        )
        cls.retirado = make(
            category=cls.pollo,
            name="Pechuga Retirada",
            price_per_kg=Decimal("99.00"),
            is_active=False,
        )

    def setUp(self):
        self.url = reverse("inventory:list")
        sign_in_as_panel_admin(self.client)

    def get(self, **params):
        return self.client.get(self.url, params)

    def chips(self, response):
        return html_between(
            response.content.decode(), '<nav aria-label="Filtrar por categoría"', "</nav>"
        )

    def test_the_page_is_served_on_the_panel_frame(self):
        response = self.get()

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "inventory/product_list.html")
        self.assertTemplateUsed(response, "panel/base.html")
        self.assertContains(
            response, "<title>Productos · Panel · Carnicería El Señor de La Misericordia</title>"
        )
        html = response.content.decode()
        self.assertEqual(re.findall(r"<h1[^>]*>\s*(.*?)\s*</h1>", html, flags=re.S), ["Productos"])

    def test_the_productos_entry_of_both_navigations_is_the_current_one(self):
        html = self.get().content.decode()

        self.assertEqual(
            current_links(html_between(html, "<aside", "</aside>")), {"/panel/productos/": "page"}
        )

    def test_the_top_bar_offers_a_new_product(self):
        html = self.get().content.decode()

        header = html_between(html, "<header", "</header>")
        self.assertEqual(
            [a["href"] for a in anchors(header)],
            [reverse("inventory:package_create"), reverse("inventory:create")],
        )
        self.assertIn("Armar paquete", header)
        self.assertIn("Nuevo producto", header)

    def test_every_product_is_a_row_with_its_data(self):
        html = self.get().content.decode()

        self.assertEqual(
            row_text(html, "Alas Adobadas"),
            "Alas Adobadas Pollo $129.00 / kg Existencia 80 Activo "
            "Ver Alas Adobadas Editar Alas Adobadas",
        )
        self.assertEqual(
            len(re.findall(r'<tr role="row"', html)), 5 + 1
        )  # the products and the header

    def test_a_price_over_a_thousand_is_grouped_and_every_price_names_its_unit(self):
        html = self.get().content.decode()

        self.assertIn("$1,599.00 / paquete", row_text(html, "Paquete Asador 4 a 6 Personas"))
        self.assertIn("$389.00 / kg", row_text(html, "Paquete Carnitas por Kilo"))
        self.assertIn("$250.00 / pieza", row_text(html, "Gorra Bordada"))

    def test_a_product_that_is_off_says_inactivo(self):
        html = self.get().content.decode()

        self.assertIn("Inactivo", row_text(html, "Pechuga Retirada"))
        self.assertNotIn("Activo", row_text(html, "Pechuga Retirada").replace("Inactivo", ""))

    def test_the_links_of_a_row_go_to_the_detail_and_the_edit_page(self):
        html = self.get().content.decode()

        row = next(
            row
            for row in re.findall(r'<tr role="row".*?</tr>', html, flags=re.S)
            if f">{self.alas.name}</a>" in row
        )
        self.assertEqual(
            [a["href"] for a in anchors(row)],
            [
                reverse("inventory:detail", args=[self.alas.pk]),
                reverse("inventory:detail", args=[self.alas.pk]),
                reverse("inventory:update", args=[self.alas.pk]),
            ],
        )

    def test_the_chips_count_the_products_of_every_category_and_the_total(self):
        chips = self.chips(self.get())

        pairs = re.findall(
            r'<span>([^<]+)</span><span class="tabular-nums[^>]*>(\d+)</span>', chips
        )
        self.assertEqual(
            pairs,
            [
                ("Todas", "5"),
                ("Carnes Rojas", "0"),
                ("Cortes Especiales", "0"),
                ("Cerdo", "0"),
                ("Pollo", "2"),
                ("Embutidos", "0"),
                ("Preparadas", "0"),
                ("Ofertas", "2"),
                ("Merch", "1"),
                ("Otros", "0"),
            ],
        )

    def test_the_counts_do_not_follow_the_search_or_the_filter(self):
        response = self.get(q="Gorra", category=self.merch.pk)

        self.assertEqual(response.context["total_products"], 5)
        counts = {
            category.name: category.product_count for category in response.context["categories"]
        }
        self.assertEqual(counts["Pollo"], 2)
        self.assertEqual(counts["Merch"], 1)
        self.assertEqual(response.context["page_obj"].paginator.count, 1)

    def test_todas_is_the_current_chip_when_no_category_is_chosen(self):
        chips = self.chips(self.get(q="Alas"))

        self.assertEqual(current_links(chips), {"/panel/productos/?q=Alas": "true"})

    def test_the_chosen_category_is_the_current_chip(self):
        chips = self.chips(self.get(category=self.pollo.pk))

        self.assertEqual(current_links(chips), {f"?category={self.pollo.pk}": "true"})

    def test_a_category_that_matches_no_chip_leaves_none_current(self):
        self.assertEqual(current_links(self.chips(self.get(category=999))), {})

    def test_the_chips_keep_the_search_and_drop_the_page(self):
        chips = self.chips(self.get(q="a", category=self.pollo.pk, page=2))

        hrefs = [a["href"] for a in anchors(chips)]
        self.assertEqual(hrefs[0], "/panel/productos/?q=a")
        self.assertEqual(hrefs[1], f"?q=a&category={Category.objects.order_by('order')[0].pk}")
        self.assertTrue(all("page=" not in href for href in hrefs))
        self.assertTrue(all("q=a" in href for href in hrefs))

    def test_the_search_form_keeps_the_text_and_the_chosen_category(self):
        html = self.get(q="alas", category=self.pollo.pk).content.decode()

        form = html_between(html, '<form method="get"', "</form>")
        self.assertIn('action="/panel/productos/"', form)
        self.assertIn('role="search"', form)
        self.assertIn('name="q" value="alas"', form)
        self.assertIn(f'<input type="hidden" name="category" value="{self.pollo.pk}" />', form)

    def test_the_search_form_sends_no_category_when_none_is_chosen(self):
        html = self.get().content.decode()

        form = html_between(html, '<form method="get"', "</form>")
        self.assertNotIn('name="category"', form)
        self.assertIn('name="q" value=""', form)

    def test_what_is_typed_in_the_search_is_escaped(self):
        html = self.get(q='"><script>alert(1)</script>').content.decode()

        self.assertNotIn("<script>alert", html)
        self.assertIn('value="&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;"', html)

    def test_a_product_name_is_escaped(self):
        Product.objects.create(
            category=self.pollo, name="<img src=x onerror=alert(1)>", price_per_kg=Decimal("1.00")
        )

        html = self.get().content.decode()

        self.assertNotIn("<img src=x", html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", html)

    def test_no_match_shows_the_empty_state_with_its_two_ways_out(self):
        response = self.get(q="nada de esto")

        self.assertContains(response, "Ningún producto coincide con la búsqueda")
        html = response.content.decode()
        self.assertNotIn("<table", html)
        empty = html_between(html, '<section aria-labelledby="vacio-titulo"', "</section>")
        self.assertEqual(
            [(a["href"], a.get("class") is not None) for a in anchors(empty)],
            [("/panel/productos/", True), ("/panel/productos/nuevo/", True)],
        )

    def test_the_example_rows_of_the_design_are_not_there(self):
        # The redesign drew the first 20 real products; none of them is in this database.
        html = self.get().content.decode()

        for name in ("Alas Naturales", "Arrachera", "Tomahawk"):
            with self.subTest(name=name):
                self.assertNotIn(name, html)

    def test_the_list_runs_the_same_queries_whatever_the_number_of_products(self):
        with CaptureQueriesContext(connection) as few:
            self.get()
        Product.objects.bulk_create(
            Product(
                category=self.merch if i % 2 else self.pollo,
                name=f"Extra {i:02d}",
                price_per_kg=Decimal("10.00"),
                price_per_lb=price_per_lb_for(Decimal("10.00")),
            )
            for i in range(15)
        )

        with CaptureQueriesContext(connection) as many:
            response = self.get()

        self.assertEqual(len(response.context["page_obj"]), 20)
        self.assertEqual(len(many), len(few))


class StoreImageUrlTests(SimpleTestCase):
    """Django is the store now: it serves the store's public/ folder at the root (WHITENOISE_ROOT),
    so a product picture is a path of this same site."""

    def test_a_path_of_the_store_is_served_by_this_site(self):
        self.assertEqual(
            store_image_url("/img/products/tomahawk.webp"), "/img/products/tomahawk.webp"
        )

    def test_a_path_without_the_leading_slash_gets_one(self):
        self.assertEqual(store_image_url("img/products/res.webp"), "/img/products/res.webp")

    def test_whitespace_around_the_path_is_ignored(self):
        self.assertEqual(store_image_url("  /img/a.webp \n"), "/img/a.webp")

    def test_an_absolute_http_address_is_kept(self):
        self.assertEqual(store_image_url("https://cdn.example/a.png"), "https://cdn.example/a.png")

    def test_nothing_gives_nothing(self):
        for empty in (None, "", "   "):
            with self.subTest(empty=empty):
                self.assertEqual(store_image_url(empty), "")

    def test_an_address_that_is_not_a_picture_is_refused(self):
        for address in (
            "javascript:alert(1)",
            "data:image/png;base64,AAAA",
            "ftp://x.example/a.png",
            "//evil.example/a.png",
            "/../../etc/passwd",
        ):
            with self.subTest(address=address):
                self.assertEqual(store_image_url(address), "")

    def test_a_backslash_or_a_hidden_second_slash_is_refused(self):
        # Browsers read a backslash as a slash and drop tabs and newlines inside an address, so
        # each of these becomes `//evil.example` (another site) or climbs with `..`.
        for address in (
            "/\\evil.example/a.png",
            "\\\\evil.example/a.png",
            "\\/evil.example/a.png",
            "img\\..\\x.png",
            "img/a\\b.png",
            "/\t/evil.example/a.png",
            "/\n/evil.example/a.png",
            "///evil.example/a.png",
        ):
            with self.subTest(address=address):
                self.assertEqual(store_image_url(address), "")

    def test_a_percent_encoded_path_is_refused(self):
        # The browser decodes these before it resolves the path: `%2e%2e` climbs to /panel/,
        # `%2f` and `%5c` hide a second slash, `%00` ends the name. No store picture uses `%`.
        for address in (
            "/img/%2e%2e/%2e%2e/panel/",
            "/img/%2E%2E/panel/",
            "/%2fevil.example/a.png",
            "/%5cevil.example/a.png",
            "img/a.png%00.html",
            "img/%252e%252e/panel/",
        ):
            with self.subTest(address=address):
                self.assertEqual(store_image_url(address), "")

    def test_the_paths_accepted_today_are_still_accepted(self):
        for address, expected in (
            ("/img/products/tomahawk.webp", "/img/products/tomahawk.webp"),
            ("img/products/res.webp", "/img/products/res.webp"),
            ("/media/products/7/a-b_c.v2.webp", "/media/products/7/a-b_c.v2.webp"),
            ("https://cdn.example/a.png", "https://cdn.example/a.png"),
            ("http://cdn.example/a.png", "http://cdn.example/a.png"),
        ):
            with self.subTest(address=address):
                self.assertEqual(store_image_url(address), expected)

    def test_the_product_exposes_it_as_image_src(self):
        self.assertEqual(Product(image_url="/img/a.webp").image_src, "/img/a.webp")
        self.assertEqual(Product(image_url=None).image_src, "")


class StorePublicFolderTests(SimpleTestCase):
    def test_django_serves_the_store_public_folder_at_the_root(self):
        self.assertEqual(Path(settings.WHITENOISE_ROOT).name, "public")
        self.assertTrue((Path(settings.WHITENOISE_ROOT) / "img").is_dir())


class ProductDetailPageTests(TestCase):
    """The detail as the redesign drew it (kit/productos/detalle.html), with a real product."""

    fixtures = ["categories.json"]

    @classmethod
    def setUpTestData(cls):
        by_slug = {category.slug: category for category in Category.objects.all()}
        cls.cortes = by_slug["cortes-especiales"]
        cls.ofertas = by_slug["ofertas"]
        cls.merch = by_slug["merch"]
        cls.tomahawk = Product.objects.create(
            category=cls.cortes,
            name="Tomahawk",
            description="Rib eye con el hueso largo entero.",
            price_per_kg=Decimal("649.00"),
            stock=15,
            min_quantity_kg=Decimal("0.800"),
            image_url="/img/products/tomahawk.webp",
        )

    def setUp(self):
        sign_in_as_panel_admin(self.client)

    def page(self, product=None):
        product = product or self.tomahawk
        return self.client.get(reverse("inventory:detail", args=[product.pk]))

    def text(self, response):
        """The text of the page, with the tags and the extra whitespace gone."""
        main = html_between(response.content.decode(), "<main", "</main>")
        return " ".join(unescape(strip_tags(main)).split())

    def test_the_page_is_served_on_the_panel_frame(self):
        response = self.page()

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "inventory/product_detail.html")
        self.assertTemplateUsed(response, "panel/base.html")
        self.assertContains(
            response,
            f"<title>Tomahawk · Productos · {PANEL_TITLE}</title>",
        )
        html = response.content.decode()
        self.assertEqual(re.findall(r"<h1[^>]*>\s*(.*?)\s*</h1>", html, flags=re.S), ["Tomahawk"])
        self.assertEqual(
            current_links(html_between(html, "<aside", "</aside>")), {"/panel/productos/": "page"}
        )

    def test_the_breadcrumb_goes_back_to_the_list(self):
        html = self.page().content.decode()

        crumbs = html_between(html, '<nav aria-label="Ruta"', "</nav>")
        self.assertEqual([a["href"] for a in anchors(crumbs)], ["/panel/productos/"])
        self.assertIn('<span aria-current="page" class="min-w-0 text-text">Tomahawk</span>', crumbs)

    def test_the_data_of_the_product_are_shown(self):
        text = self.text(self.page())

        self.assertIn("$649.00 / kg · $294.38 / lb", text)
        self.assertIn("Categoría Cortes Especiales", text)
        self.assertIn("Descripción Rib eye con el hueso largo entero.", text)
        self.assertIn("Cantidad mínima 0.800 kg", text)
        self.assertIn("Existencia 15", text)
        self.assertIn("Activo", text)

    def test_a_package_has_no_price_per_pound(self):
        paquete = Product.objects.create(
            category=self.ofertas,
            name="Paquete Asador 4 a 6 Personas",
            price_per_kg=Decimal("1599.00"),
            price_unit="package",
        )

        text = self.text(self.page(paquete))

        self.assertIn("$1,599.00 / paquete", text)
        self.assertNotIn("/ lb", text)

    def test_a_piece_has_no_price_per_pound(self):
        gorra = Product.objects.create(
            category=self.merch,
            name="Gorra Bordada",
            price_per_kg=Decimal("250.00"),
            price_unit="piece",
        )

        text = self.text(self.page(gorra))

        self.assertIn("$250.00 / pieza", text)
        self.assertNotIn("/ lb", text)

    def test_a_package_priced_by_weight_keeps_the_price_per_pound(self):
        carnitas = Product.objects.create(
            category=self.ofertas, name="Paquete Carnitas por Kilo", price_per_kg=Decimal("389.00")
        )

        self.assertIn("$389.00 / kg · $176.45 / lb", self.text(self.page(carnitas)))

    def test_the_picture_comes_from_the_store(self):
        response = self.page()

        self.assertContains(response, '<img src="/img/products/tomahawk.webp"')
        self.assertIn("Imagen registrada: /img/products/tomahawk.webp", self.text(response))

    def test_a_product_without_a_picture_says_so_and_draws_no_img(self):
        sin_foto = Product.objects.create(
            category=self.cortes, name="Sin Foto", price_per_kg=Decimal("10.00")
        )

        response = self.page(sin_foto)

        self.assertNotContains(response, "<img")
        self.assertIn("Este producto no tiene imagen registrada.", self.text(response))

    def test_a_picture_that_is_not_an_address_is_not_pointed_at(self):
        raro = Product.objects.create(
            category=self.cortes,
            name="Raro",
            price_per_kg=Decimal("10.00"),
            image_url="javascript:alert(1)",
        )

        response = self.page(raro)

        self.assertNotContains(response, "<img")
        self.assertNotContains(response, 'src="javascript:')

    def test_an_inactive_product_says_inactivo(self):
        retirado = Product.objects.create(
            category=self.cortes, name="Retirado", price_per_kg=Decimal("10.00"), is_active=False
        )

        self.assertIn("Inactivo", self.text(self.page(retirado)))

    def test_a_product_without_a_description_says_so(self):
        text = self.text(
            self.page(
                Product.objects.create(
                    category=self.cortes, name="Sin Texto", price_per_kg=Decimal("10.00")
                )
            )
        )

        self.assertIn("Descripción Sin descripción", text)

    def test_the_cut_spec_is_listed_field_by_field(self):
        CutSpec.objects.create(
            product=self.tomahawk,
            avg_piece_weight_kg=Decimal("1.350"),
            thickness_min_in=Decimal("1.00"),
            thickness_max_in=Decimal("2.00"),
            thickness_default_in=Decimal("1.50"),
            supplier="Rancho Sur",
            presentation=CutSpec.Presentation.PIECE,
            notes="Madurada 21 días.",
        )

        text = self.text(self.page())

        self.assertIn("Peso promedio por pieza (kg) 1.350", text)
        self.assertIn("Grosor mínimo (in) 1.00", text)
        self.assertIn("Grosor máximo (in) 2.00", text)
        self.assertIn("Grosor por defecto (in) 1.50", text)
        self.assertIn("Proveedor Rancho Sur", text)
        self.assertIn("Presentación Pieza", text)
        self.assertIn("Notas Madurada 21 días.", text)
        self.assertNotIn("Este producto no tiene especificación de corte.", text)

    def test_a_spec_field_left_empty_shows_a_dash_and_a_zero_shows_zero(self):
        CutSpec.objects.create(product=self.tomahawk, avg_piece_weight_kg=Decimal("0"))

        text = self.text(self.page())

        self.assertIn("Peso promedio por pieza (kg) 0.000", text)
        self.assertIn("Grosor mínimo (in) —", text)
        self.assertIn("Proveedor —", text)
        self.assertIn("Presentación —", text)
        self.assertIn("Notas —", text)

    def test_a_product_without_a_spec_offers_to_add_one(self):
        response = self.page()

        self.assertIn("Este producto no tiene especificación de corte.", self.text(response))
        html = response.content.decode()
        section = html_between(html, '<section aria-labelledby="spec-titulo"', "</section>")
        self.assertEqual(
            [a["href"] for a in anchors(section)],
            [reverse("inventory:update", args=[self.tomahawk.pk])],
        )

    def test_the_two_actions_go_to_the_edit_and_the_delete_pages(self):
        html = self.page().content.decode()

        actions = html[
            html.rindex('<div class="flex flex-col gap-3 sm:flex-row">') : html.index("</main>")
        ]
        self.assertEqual(
            [a["href"] for a in anchors(actions)],
            [
                reverse("inventory:update", args=[self.tomahawk.pk]),
                reverse("inventory:delete", args=[self.tomahawk.pk]),
            ],
        )
        self.assertIn("Eliminar o desactivar", actions)

    def test_the_name_and_the_description_are_escaped(self):
        raro = Product.objects.create(
            category=self.cortes,
            name="<b>Negrita</b>",
            description='<script>alert("x")</script>',
            price_per_kg=Decimal("10.00"),
        )

        html = self.page(raro).content.decode()

        self.assertNotIn("<b>Negrita", html)
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;b&gt;Negrita&lt;/b&gt;", html)

    def test_the_message_of_a_save_shows_on_the_page_it_lands_on(self):
        data = {
            "name": "Tomahawk",
            "category": self.cortes.pk,
            "price_per_kg": "649.00",
            "min_quantity_kg": "0.800",
            "stock": "20",
            "is_active": "on",
        }

        response = self.client.post(
            reverse("inventory:update", args=[self.tomahawk.pk]), data, follow=True
        )

        self.assertTemplateUsed(response, "inventory/product_detail.html")
        self.assertIn('Producto "Tomahawk" actualizado correctamente.', self.text(response))

    def test_an_unknown_product_is_a_404(self):
        self.assertEqual(
            self.client.get(reverse("inventory:detail", args=[999999])).status_code, 404
        )


class ControlParser(HTMLParser):
    """Collect the controls of a form: the attributes by name, the options of each select and the
    text of each textarea."""

    def __init__(self):
        super().__init__()
        self.controls = {}
        self.options = {}
        self.texts = {}
        self._select = None
        self._option = None
        self._textarea = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("input", "select", "textarea") and attrs.get("name"):
            self.controls[attrs["name"]] = attrs
        if tag == "select":
            self._select = attrs["name"]
            self.options[self._select] = []
        elif tag == "option" and self._select:
            self._option = [attrs.get("value"), "", "selected" in attrs]
            self.options[self._select].append(self._option)
        elif tag == "textarea":
            self._textarea = attrs["name"]
            self.texts[self._textarea] = ""

    def handle_endtag(self, tag):
        if tag == "select":
            self._select = None
        elif tag == "option":
            self._option = None
        elif tag == "textarea":
            self._textarea = None

    def handle_data(self, data):
        if self._option is not None:
            self._option[1] += data
        elif self._textarea is not None:
            self.texts[self._textarea] += data


def form_controls(html):
    """Parse the <main> of a page and return its ControlParser."""
    parser = ControlParser()
    parser.feed(html_between(html, "<main", "</main>"))
    return parser


class ProductFormPageTests(TestCase):
    """The create and edit page as the redesign drew it (kit/productos/form.html)."""

    fixtures = ["categories.json"]

    @classmethod
    def setUpTestData(cls):
        cls.cortes = Category.objects.get(slug="cortes-especiales")
        cls.tomahawk = Product.objects.create(
            category=cls.cortes,
            name="Tomahawk",
            description="Rib eye con el hueso largo entero.",
            price_per_kg=Decimal("649.00"),
            stock=15,
            min_quantity_kg=Decimal("0.800"),
            image_url="/img/products/tomahawk.webp",
        )

    def setUp(self):
        self.create_url = reverse("inventory:create")
        self.edit_url = reverse("inventory:update", args=[self.tomahawk.pk])
        sign_in_as_panel_admin(self.client)

    def create_page(self):
        return self.client.get(self.create_url).content.decode()

    def edit_page(self):
        return self.client.get(self.edit_url).content.decode()

    def post(self, **overrides):
        data = {
            "name": "Tomahawk",
            "category": self.cortes.pk,
            "price_per_kg": "649.00",
            "min_quantity_kg": "0.800",
            "stock": "15",
            "is_active": "on",
            **overrides,
        }
        return self.client.post(self.edit_url, data)

    def main_text(self, html):
        return " ".join(unescape(strip_tags(html_between(html, "<main", "</main>"))).split())

    def test_the_create_page_is_served_on_the_frame_with_its_own_title(self):
        response = self.client.get(self.create_url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "inventory/product_form.html")
        self.assertTemplateUsed(response, "panel/base.html")
        self.assertContains(
            response,
            f"<title>Nuevo producto · Productos · {PANEL_TITLE}</title>",
        )
        html = response.content.decode()
        self.assertEqual(
            re.findall(r"<h1[^>]*>\s*(.*?)\s*</h1>", html, flags=re.S), ["Nuevo producto"]
        )
        self.assertEqual(
            current_links(html_between(html, "<aside", "</aside>")), {"/panel/productos/": "page"}
        )

    def test_the_create_page_has_no_confirmation_and_calculates_the_price_per_pound(self):
        html = self.create_page()

        self.assertNotIn("confirm", form_controls(html).controls)
        text = self.main_text(html)
        self.assertNotIn("Confirmar cambio de precio o cantidad mínima", text)
        self.assertIn("Precio guardado, en otras unidades Se calcula al guardar", text)

    def test_the_create_page_breadcrumb_and_cancel_go_back_to_the_list(self):
        html = self.create_page()

        crumbs = html_between(html, '<nav aria-label="Ruta"', "</nav>")
        self.assertEqual([a["href"] for a in anchors(crumbs)], ["/panel/productos/"])
        self.assertIn('aria-current="page" class="min-w-0 text-text">Nuevo producto</span>', crumbs)
        form = html_between(html_between(html, "<main", "</main>"), "<form", "</form>")
        self.assertEqual([a["href"] for a in anchors(form)], ["/panel/productos/"])

    def test_the_edit_page_has_its_title_the_breadcrumb_and_a_cancel_to_the_detail(self):
        response = self.client.get(self.edit_url)

        self.assertContains(
            response,
            f"<title>Editar producto · Productos · {PANEL_TITLE}</title>",
        )
        html = response.content.decode()
        crumbs = html_between(html, '<nav aria-label="Ruta"', "</nav>")
        detail = reverse("inventory:detail", args=[self.tomahawk.pk])
        self.assertEqual([a["href"] for a in anchors(crumbs)], ["/panel/productos/", detail])
        self.assertIn("Tomahawk", crumbs)
        form = html_between(html_between(html, "<main", "</main>"), "<form", "</form>")
        self.assertEqual([a["href"] for a in anchors(form)], [detail])

    def test_the_form_posts_to_the_page_it_is_on_with_the_csrf_token(self):
        html = self.edit_page()

        form_tag = re.search(r"<form[^>]*>", html_between(html, "<main", "</main>")).group(0)
        self.assertIn('method="post"', form_tag)
        self.assertNotIn("action=", form_tag)
        main = html_between(html, "<main", "</main>")
        self.assertIn("csrfmiddlewaretoken", html_between(main, "<form", "</form>"))

    def test_the_edit_page_is_filled_with_the_stored_values(self):
        parser = form_controls(self.edit_page())

        self.assertEqual(parser.controls["name"]["value"], "Tomahawk")
        self.assertEqual(parser.controls["price_per_kg"]["value"], "649.00")
        self.assertEqual(parser.controls["min_quantity_kg"]["value"], "0.800")
        self.assertEqual(parser.controls["stock"]["value"], "15")
        self.assertEqual(parser.controls["image_url"]["value"], "/img/products/tomahawk.webp")
        self.assertIn("checked", parser.controls["is_active"])
        self.assertEqual(parser.texts["description"].strip(), "Rib eye con el hueso largo entero.")
        selected = [label for value, label, chosen in parser.options["category"] if chosen]
        self.assertEqual(selected, ["Cortes Especiales"])

    def test_the_price_per_pound_is_text_and_not_a_field(self):
        html = self.edit_page()

        self.assertNotIn("price_per_lb", form_controls(html).controls)
        self.assertIn("$294.38 por libra", self.main_text(html))

    def test_the_confirmation_checkbox_is_there_when_editing_and_starts_unticked(self):
        confirm = form_controls(self.edit_page()).controls["confirm"]

        self.assertEqual(confirm["type"], "checkbox")
        self.assertEqual(confirm["value"], "1")
        self.assertNotIn("checked", confirm)
        self.assertNotIn("required", confirm)

    def test_the_text_fields_are_text_inputs_and_the_picture_path_is_not_a_url_input(self):
        controls = form_controls(self.edit_page()).controls

        for name in ("name", "image_url", "supplier"):
            with self.subTest(name=name):
                self.assertEqual(controls[name]["type"], "text")
        # type="url" refuses a relative path such as /img/products/tomahawk.webp.
        self.assertEqual(controls["image_url"]["inputmode"], "url")
        self.assertEqual(controls["supplier"]["maxlength"], "120")

    def test_the_numbers_carry_their_steps_and_limits(self):
        controls = form_controls(self.edit_page()).controls

        expected = {
            "price_per_kg": ("0.01", "0.01"),
            "min_quantity_kg": ("0.001", "0"),
            # Kilos with grams since comercio-v1 A1 (numeric(10,3)).
            "stock": ("0.001", "0"),
            "avg_piece_weight_kg": ("0.001", "0"),
            "thickness_min_in": ("0.01", "0"),
            "thickness_max_in": ("0.01", "0"),
            "thickness_default_in": ("0.01", "0"),
        }
        for name, (step, minimum) in expected.items():
            with self.subTest(name=name):
                self.assertEqual(controls[name]["type"], "number")
                self.assertEqual(controls[name]["step"], step)
                self.assertEqual(controls[name]["min"], minimum)

    def test_only_the_fields_the_form_requires_are_marked_required(self):
        controls = form_controls(self.edit_page()).controls

        required = {name for name, attrs in controls.items() if "required" in attrs}
        self.assertEqual(required, {"name", "category", "price_per_kg", "min_quantity_kg", "stock"})

    def test_the_category_select_starts_with_the_prompt_and_lists_the_nine_categories(self):
        options = form_controls(self.create_page()).options["category"]

        self.assertEqual(options[0][:2], ["", "Elige una categoría"])
        self.assertEqual(
            [label for _, label, _ in options[1:]],
            [category.name for category in Category.objects.all()],
        )
        self.assertEqual(len(options), 10)

    def test_the_presentation_select_calls_the_blank_choice_sin_definir(self):
        options = form_controls(self.create_page()).options["presentation"]

        self.assertEqual(
            [(value, label) for value, label, _ in options],
            [("", "Sin definir"), ("piece", "Pieza"), ("package", "Paquete")],
        )

    def test_the_page_has_no_row_of_dashes_where_the_prompt_goes(self):
        self.assertNotIn("---------", self.edit_page())

    def test_every_control_wears_the_classes_of_the_kit(self):
        controls = form_controls(self.edit_page()).controls

        expected = {
            "name": ("h-12", "rounded-control", "border-border-control", "px-4"),
            "description": ("py-3", "rounded-control"),
            "price_per_kg": ("pl-8", "tabular-nums"),
            "min_quantity_kg": ("pr-11", "tabular-nums"),
            "category": ("appearance-none", "pr-11"),
            "is_active": ("peer", "appearance-none", "cursor-pointer"),
        }
        for name, classes in expected.items():
            for css_class in classes:
                with self.subTest(name=name, css_class=css_class):
                    self.assertIn(css_class, controls[name]["class"].split())

    def test_a_fresh_form_shows_no_alert_and_no_error(self):
        html = self.edit_page()

        self.assertNotIn('role="alert"', html)
        self.assertNotIn('id="error-', html)
        self.assertNotIn('aria-invalid="true"', html)

    def test_an_invalid_save_shows_the_alert_and_each_error_next_to_its_field(self):
        response = self.post(name="", price_per_kg="0", thickness_min_in="3", thickness_max_in="1")

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "inventory/product_form.html")
        html = response.content.decode()
        self.assertIn(
            "Revisa los campos marcados. No se guardó nada todavía.", self.main_text(html)
        )
        for name in ("name", "price_per_kg", "thickness_min_in"):
            with self.subTest(name=name):
                self.assertIn(f'<p id="error-{name}"', html)
                self.assertEqual(form_controls(html).controls[name]["aria-invalid"], "true")
        controls = form_controls(html).controls
        self.assertNotIn("aria-invalid", controls["stock"])
        self.assertNotIn("aria-invalid", controls["thickness_max_in"])
        self.assertIn("Este campo es obligatorio.", html)
        self.assertIn("El grosor mínimo no puede ser mayor que el grosor máximo.", html)
        self.assertEqual(Product.objects.get(pk=self.tomahawk.pk).price_per_kg, Decimal("649.00"))

    def test_what_was_typed_comes_back_with_the_errors(self):
        response = self.post(name="", stock="-3", supplier="Rancho Sur", confirm="1")

        controls = form_controls(response.content.decode()).controls
        self.assertEqual(controls["stock"]["value"], "-3")
        self.assertEqual(controls["supplier"]["value"], "Rancho Sur")
        self.assertIn("checked", controls["confirm"])

    def test_the_switch_comes_back_off_when_it_was_sent_off(self):
        data = {"name": "", "category": self.cortes.pk, "price_per_kg": "10", "stock": "1"}

        response = self.client.post(self.edit_url, data)

        self.assertNotIn("checked", form_controls(response.content.decode()).controls["is_active"])

    def test_what_comes_back_is_escaped(self):
        response = self.post(name='"><script>alert(1)</script>', price_per_kg="0")

        html = response.content.decode()
        self.assertNotIn("<script>alert", html)
        self.assertIn("&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;", html)

    def test_an_error_that_belongs_to_no_field_is_said_in_the_alert(self):
        error = ValidationError("Este producto ya existe en la tienda.")

        with mock.patch.object(ProductForm, "clean", side_effect=error):
            response = self.post()

        self.assertIn(
            "Revisa los campos marcados. No se guardó nada todavía. "
            "Este producto ya existe en la tienda.",
            self.main_text(response.content.decode()),
        )

    def test_the_page_still_saves_a_valid_edit(self):
        response = self.post(stock="20")

        self.assertRedirects(response, reverse("inventory:detail", args=[self.tomahawk.pk]))
        self.assertEqual(Product.objects.get(pk=self.tomahawk.pk).stock, 20)


def page_text(html):
    """The text of the <main> of a page, with the tags gone and the whitespace squashed."""
    return " ".join(unescape(strip_tags(html_between(html, "<main", "</main>"))).split())


def main_form(html):
    """The form of the page itself: the first form of the page is the sign-out of the sidebar."""
    return html_between(html_between(html, "<main", "</main>"), "<form", "</form>")


class ProductConfirmPricePageTests(TestCase):
    """The page that asks to confirm a new price or minimum (kit/productos/confirm-precio)."""

    fixtures = ["categories.json"]

    @classmethod
    def setUpTestData(cls):
        cls.product = Product.objects.create(
            category=Category.objects.get(slug="cortes-especiales"),
            name="Tomahawk",
            price_per_kg=Decimal("649.00"),
            stock=15,
            min_quantity_kg=Decimal("0.800"),
        )

    def setUp(self):
        self.url = reverse("inventory:update", args=[self.product.pk])
        self.detail_url = reverse("inventory:detail", args=[self.product.pk])
        sign_in_as_panel_admin(self.client)

    def post(self, **overrides):
        data = {
            "name": "Tomahawk",
            "category": self.product.category_id,
            "price_per_kg": "649.00",
            "min_quantity_kg": "0.800",
            "stock": "15",
            "is_active": "on",
            **overrides,
        }
        return self.client.post(self.url, data)

    def test_the_page_is_served_on_the_frame_with_its_own_title(self):
        response = self.post(price_per_kg="679.00")

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "inventory/product_confirm_price_change.html")
        self.assertTemplateUsed(response, "panel/base.html")
        self.assertContains(
            response, f"<title>Confirmar cambio de precio · Productos · {PANEL_TITLE}</title>"
        )
        html = response.content.decode()
        self.assertEqual(
            re.findall(r"<h1[^>]*>\s*(.*?)\s*</h1>", html, flags=re.S),
            ["Confirmar cambio de precio"],
        )
        self.assertEqual(
            current_links(html_between(html, "<aside", "</aside>")), {"/panel/productos/": "page"}
        )

    def test_a_new_price_shows_before_and_after_and_nothing_about_the_minimum(self):
        text = page_text(self.post(price_per_kg="679.00").content.decode())

        self.assertIn("Confirmar cambios en “Tomahawk”", text)
        self.assertIn("Precio por kg Antes $649.00 Después $679.00", text)
        self.assertNotIn("Cantidad mínima", text)

    def test_a_new_minimum_shows_before_and_after_and_nothing_about_the_price(self):
        text = page_text(self.post(min_quantity_kg="1.2").content.decode())

        self.assertIn("Cantidad mínima Antes 0.800 kg Después 1.200 kg", text)
        self.assertNotIn("Precio por kg", text)

    def test_both_changes_are_listed_price_first(self):
        text = page_text(self.post(price_per_kg="679", min_quantity_kg="0.25").content.decode())

        self.assertIn("Precio por kg Antes $649.00 Después $679.00", text)
        self.assertIn("Cantidad mínima Antes 0.800 kg Después 0.250 kg", text)
        self.assertLess(text.index("Precio por kg"), text.index("Cantidad mínima"))

    def test_amounts_are_grouped_and_the_minimum_always_has_three_decimals(self):
        text = page_text(self.post(price_per_kg="1599", min_quantity_kg="2").content.decode())

        self.assertIn("Después $1,599.00", text)
        self.assertIn("Después 2.000 kg", text)

    def test_the_page_says_what_confirming_does_not_touch(self):
        text = page_text(self.post(price_per_kg="679.00").content.decode())

        self.assertIn("El cambio se ve en la tienda en cuanto lo confirmas.", text)
        self.assertIn("Los pedidos ya hechos conservan el precio con el que se pidieron.", text)

    def test_nothing_is_saved_until_the_change_is_confirmed(self):
        self.post(price_per_kg="679.00")

        self.assertEqual(Product.objects.get(pk=self.product.pk).price_per_kg, Decimal("649.00"))

    def test_the_form_sends_every_field_again_with_confirm_and_the_csrf_token(self):
        html = self.post(price_per_kg="679.00", description='Con <hueso> y "sal"').content.decode()

        parser = form_controls(html)
        form = main_form(html)
        self.assertIn('method="post"', form)
        self.assertIn("csrfmiddlewaretoken", form)
        hidden = {
            name: attrs["value"]
            for name, attrs in parser.controls.items()
            if attrs.get("type") == "hidden" and name != "csrfmiddlewaretoken"
        }
        self.assertEqual(
            hidden,
            {
                "name": "Tomahawk",
                "category": str(self.product.category_id),
                "price_per_kg": "679.00",
                "min_quantity_kg": "0.800",
                "stock": "15",
                "is_active": "on",
                "description": 'Con <hueso> y "sal"',
                "confirm": "1",
            },
        )

    def test_a_value_sent_again_is_escaped(self):
        html = self.post(price_per_kg="679.00", name='"><script>alert(1)</script>').content.decode()

        self.assertNotIn("<script>alert", html)
        self.assertIn('value="&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;"', html)

    def test_sending_the_page_again_saves_the_change(self):
        html = self.post(price_per_kg="679.00", stock="20").content.decode()
        parser = form_controls(html)
        resent = {
            name: attrs["value"]
            for name, attrs in parser.controls.items()
            if attrs.get("type") == "hidden" and name != "csrfmiddlewaretoken"
        }

        response = self.client.post(self.url, resent)

        self.assertRedirects(response, self.detail_url)
        saved = Product.objects.get(pk=self.product.pk)
        self.assertEqual((saved.price_per_kg, saved.stock), (Decimal("679.00"), 20))

    def test_the_two_ways_out_go_to_the_list_and_to_the_detail(self):
        html = self.post(price_per_kg="679.00").content.decode()

        section = html_between(html, '<section aria-labelledby="confirmar-titulo"', "</section>")
        close = anchors(section)[0]
        self.assertEqual(close["href"], "/panel/productos/")
        self.assertEqual(close["aria-label"], "Cerrar y volver a la lista de productos")
        self.assertEqual(anchors(main_form(html))[0]["href"], self.detail_url)
        crumbs = html_between(html, '<nav aria-label="Ruta"', "</nav>")
        self.assertEqual(
            [a["href"] for a in anchors(crumbs)], ["/panel/productos/", self.detail_url]
        )

    def test_the_page_has_no_script_and_no_inline_style(self):
        html = self.post(price_per_kg="679.00").content.decode()

        for forbidden in ("<script", "<style", " style=", " onclick="):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, html)


class ProductConfirmDeletePageTests(TestCase):
    """The page that asks to delete a product, or to deactivate it when it has orders."""

    fixtures = ["categories.json"]

    def setUp(self):
        self.product = make_product(name="Tomahawk", price_per_kg=Decimal("1649.00"), stock=15)
        self.url = reverse("inventory:delete", args=[self.product.pk])
        self.detail_url = reverse("inventory:detail", args=[self.product.pk])
        sign_in_as_panel_admin(self.client)

    def get(self):
        return self.client.get(self.url)

    def test_a_product_without_orders_is_offered_for_deletion(self):
        response = self.get()

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "inventory/product_confirm_delete.html")
        self.assertTemplateUsed(response, "panel/base.html")
        self.assertContains(
            response, f"<title>Eliminar producto · Productos · {PANEL_TITLE}</title>"
        )
        html = response.content.decode()
        self.assertEqual(
            re.findall(r"<h1[^>]*>\s*(.*?)\s*</h1>", html, flags=re.S), ["Eliminar producto"]
        )
        text = page_text(html)
        self.assertIn("¿Eliminar “Tomahawk”?", text)
        self.assertIn("Esta acción no se puede deshacer.", text)
        self.assertIn("Sí, eliminar", text)
        self.assertNotIn("esactivar", text)
        self.assertNotIn("favoritos", text)

    def test_a_product_with_orders_is_offered_for_deactivation(self):
        insert_order_item(self.product)
        insert_order_item(self.product)

        response = self.get()

        self.assertContains(
            response, f"<title>Desactivar producto · Productos · {PANEL_TITLE}</title>"
        )
        html = response.content.decode()
        self.assertEqual(
            re.findall(r"<h1[^>]*>\s*(.*?)\s*</h1>", html, flags=re.S), ["Desactivar producto"]
        )
        text = page_text(html)
        self.assertIn("¿Desactivar “Tomahawk”?", text)
        self.assertIn(
            "Este producto aparece en 2 pedidos, así que no se va a eliminar: se desactivará "
            "para conservar el historial. Dejará de verse en la tienda.",
            text,
        )
        self.assertIn("Sí, desactivar", text)
        self.assertNotIn("Sí, eliminar", text)
        self.assertNotIn("Esta acción no se puede deshacer.", text)

    def test_a_single_order_is_in_the_singular(self):
        insert_order_item(self.product)

        self.assertIn("aparece en 1 pedido, así que", page_text(self.get().content.decode()))

    def test_the_favorites_that_will_go_are_counted_and_pluralised(self):
        insert_favorite(self.product)
        self.assertIn(
            "saldrá de 1 lista de favoritos de tus clientes.",
            page_text(self.get().content.decode()),
        )

        insert_favorite(self.product)
        self.assertIn(
            "saldrá de 2 listas de favoritos de tus clientes.",
            page_text(self.get().content.decode()),
        )

    def test_orders_win_over_favorites_on_the_page(self):
        insert_order_item(self.product)
        insert_favorite(self.product)

        text = page_text(self.get().content.decode())

        self.assertIn("no se va a eliminar", text)
        self.assertNotIn("favoritos", text)

    def test_the_page_shows_the_category_the_price_and_the_stock(self):
        text = page_text(self.get().content.decode())

        self.assertIn("Categoría Carnes Rojas", text)
        self.assertIn("Precio por kg $1,649.00", text)
        self.assertIn("Existencia 15", text)

    def test_the_form_posts_with_the_csrf_token_and_both_ways_out_are_links(self):
        html = self.get().content.decode()

        form = main_form(html)
        self.assertIn('method="post"', form)
        self.assertIn("csrfmiddlewaretoken", form)
        self.assertEqual([a["href"] for a in anchors(form)], [self.detail_url])
        section = html_between(html, '<section aria-labelledby="eliminar-titulo"', "</section>")
        close = anchors(section)[0]
        self.assertEqual(close["href"], "/panel/productos/")
        self.assertEqual(close["aria-label"], "Cerrar y volver a la lista de productos")

    def test_the_breadcrumb_goes_back_to_the_list_and_the_detail(self):
        html = self.get().content.decode()

        crumbs = html_between(html, '<nav aria-label="Ruta"', "</nav>")
        self.assertEqual(
            [a["href"] for a in anchors(crumbs)], ["/panel/productos/", self.detail_url]
        )
        self.assertIn("Confirmar", crumbs)

    def test_the_name_is_escaped(self):
        raro = make_product(name='<img src=x onerror="alert(1)">')

        html = self.client.get(reverse("inventory:delete", args=[raro.pk])).content.decode()

        self.assertNotIn("<img src=x", html)
        self.assertIn("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;", html)

    def test_the_page_does_not_query_the_category_apart(self):
        # The category is joined in the same query as the product, so the page costs no extra one.
        with CaptureQueriesContext(connection) as queries:
            self.get()

        category_queries = [q for q in queries.captured_queries if 'FROM "categories"' in q["sql"]]
        self.assertEqual(category_queries, [])

    def test_the_page_has_no_script_and_no_inline_style(self):
        html = self.get().content.decode()

        for forbidden in ("<script", "<style", " style=", " onclick="):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, html)


class ProductRoutesTests(SimpleTestCase):
    """The products live under /panel/productos/, with the paths and names of the contract."""

    def test_the_routes_are_the_ones_of_the_contract(self):
        # docs/CONTRATO_PANEL_DJANGO.md, section 1.
        self.assertEqual(reverse("panel:inicio"), "/panel/")
        self.assertEqual(reverse("inventory:list"), "/panel/productos/")
        self.assertEqual(reverse("inventory:create"), "/panel/productos/nuevo/")
        self.assertEqual(reverse("inventory:detail", args=[7]), "/panel/productos/7/")
        self.assertEqual(reverse("inventory:update", args=[7]), "/panel/productos/7/editar/")
        self.assertEqual(reverse("inventory:delete", args=[7]), "/panel/productos/7/eliminar/")


class ProductAccessTests(TestCase):
    """Only a panel admin gets into the products, however the request comes in."""

    fixtures = ["categories.json"]

    def setUp(self):
        self.product = make_product()
        self.routes = {
            "list": reverse("inventory:list"),
            "detail": reverse("inventory:detail", args=[self.product.pk]),
            "create": reverse("inventory:create"),
            "update": reverse("inventory:update", args=[self.product.pk]),
            "delete": reverse("inventory:delete", args=[self.product.pk]),
        }
        self.bridge = reverse("panel:acceso")

    def test_a_panel_admin_reaches_every_route(self):
        sign_in_as_panel_admin(self.client)

        for name, url in self.routes.items():
            with self.subTest(route=name):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_an_anonymous_visitor_is_sent_to_the_bridge_from_every_route(self):
        for name, url in self.routes.items():
            for method in ("get", "post"):
                with self.subTest(route=name, method=method):
                    response = getattr(self.client, method)(url)

                    self.assertRedirects(response, self.bridge, fetch_redirect_response=False)

        # The posts to create, update and delete ran into the guard, not into the views.
        self.assertEqual(list(Product.objects.all()), [self.product])
        self.assertTrue(Product.objects.get(pk=self.product.pk).is_active)

    def test_a_django_superuser_made_some_other_way_is_not_let_in(self):
        # Before the products moved under /panel/, any Django user could open them.
        self.client.force_login(get_user_model().objects.create_superuser("local"))

        for name, url in self.routes.items():
            with self.subTest(route=name):
                response = self.client.get(url)

                self.assertRedirects(response, self.bridge, fetch_redirect_response=False)

    def test_an_admin_demoted_after_signing_in_loses_the_products_at_the_next_click(self):
        admin_id = sign_in_as_panel_admin(self.client)
        with connection.cursor() as cursor:
            cursor.execute("UPDATE profiles SET role = 'customer' WHERE id = %s", [admin_id.hex])

        response = self.client.get(self.routes["list"])

        self.assertRedirects(response, self.bridge, fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_the_old_inventario_urls_are_gone_and_do_not_redirect(self):
        # The old page became the new one: there is no redirect layer to keep.
        sign_in_as_panel_admin(self.client)
        old_paths = (
            "/inventario/",
            "/inventario/1/",
            "/inventario/nuevo/",
            "/inventario/1/editar/",
            "/inventario/1/eliminar/",
        )

        for path in old_paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)


class PriceChangeTests(SimpleTestCase):
    def change(self, **overrides):
        """Return a change that touches nothing, except for the overrides."""
        values = {
            "old_price_per_kg": Decimal("549.00"),
            "new_price_per_kg": Decimal("549.00"),
            "old_min_quantity_kg": Decimal("0.000"),
            "new_min_quantity_kg": Decimal("0.000"),
        }
        return services.PriceChange(**{**values, **overrides})

    def test_an_edit_that_changes_neither_field_needs_no_confirmation(self):
        change = self.change()

        self.assertFalse(change.price_changed)
        self.assertFalse(change.min_quantity_changed)
        self.assertFalse(change.needs_confirmation)

    def test_a_new_price_needs_confirmation(self):
        change = self.change(new_price_per_kg=Decimal("600.00"))

        self.assertTrue(change.price_changed)
        self.assertFalse(change.min_quantity_changed)
        self.assertTrue(change.needs_confirmation)

    def test_a_new_minimum_quantity_needs_confirmation(self):
        change = self.change(new_min_quantity_kg=Decimal("0.250"))

        self.assertFalse(change.price_changed)
        self.assertTrue(change.min_quantity_changed)
        self.assertTrue(change.needs_confirmation)

    def test_both_fields_can_change_at_once(self):
        change = self.change(
            new_price_per_kg=Decimal("600.00"), new_min_quantity_kg=Decimal("0.250")
        )

        self.assertTrue(change.price_changed)
        self.assertTrue(change.min_quantity_changed)
        self.assertTrue(change.needs_confirmation)

    def test_the_same_amount_with_other_trailing_zeros_is_not_a_change(self):
        change = self.change(new_price_per_kg=Decimal("549"), new_min_quantity_kg=Decimal("0"))

        self.assertFalse(change.needs_confirmation)


class FindReferencesTests(TestCase):
    fixtures = ["categories.json"]

    def test_a_product_nobody_points_at_has_no_references(self):
        references = services.find_references(make_product())

        self.assertEqual(references, services.ProductReferences(orders=0, favorites=0))

    def test_it_counts_the_order_items_and_the_favorites_of_the_product(self):
        product = make_product()
        insert_order_item(product)
        insert_order_item(product)
        insert_favorite(product)

        references = services.find_references(product)

        self.assertEqual(references.orders, 2)
        self.assertEqual(references.favorites, 1)

    def test_rows_that_point_at_another_product_are_not_counted(self):
        product = make_product()
        other = make_product("T-Bone")
        insert_order_item(other)
        insert_favorite(other)

        self.assertEqual(services.find_references(product), (0, 0))


class DeleteOrDeactivateTests(TestCase):
    fixtures = ["categories.json"]

    def test_a_product_without_references_is_deleted(self):
        product = make_product()
        product_id = product.pk

        outcome = services.delete_or_deactivate(product)

        self.assertFalse(outcome.deactivated)
        self.assertEqual(outcome.favorites_removed, 0)
        self.assertFalse(Product.objects.filter(pk=product_id).exists())

    def test_the_outcome_counts_the_favorites_that_went_with_a_deleted_product(self):
        product = make_product()
        insert_favorite(product)
        insert_favorite(product)
        product_id = product.pk

        outcome = services.delete_or_deactivate(product)

        self.assertFalse(outcome.deactivated)
        self.assertEqual(outcome.favorites_removed, 2)
        self.assertFalse(Product.objects.filter(pk=product_id).exists())

    def test_a_product_with_order_items_is_deactivated_instead_of_deleted(self):
        product = make_product()
        insert_order_item(product)

        outcome = services.delete_or_deactivate(product)

        self.assertTrue(outcome.deactivated)
        self.assertEqual(outcome.favorites_removed, 0)
        product.refresh_from_db()
        self.assertFalse(product.is_active)

    def test_orders_win_over_favorites(self):
        # The product is kept, so no favorite lost it and none is reported.
        product = make_product()
        insert_order_item(product)
        insert_favorite(product)

        outcome = services.delete_or_deactivate(product)

        self.assertEqual(outcome, services.DeleteOutcome(deactivated=True, favorites_removed=0))
        self.assertTrue(Product.objects.filter(pk=product.pk).exists())

    def test_deactivating_writes_only_the_is_active_column(self):
        product = make_product(stock=12)
        insert_order_item(product)
        # The stock changes after this copy of the product was read.
        Product.objects.filter(pk=product.pk).update(stock=99)

        services.delete_or_deactivate(product)

        stored = Product.objects.get(pk=product.pk)
        self.assertFalse(stored.is_active)
        self.assertEqual(stored.stock, 99)

    def test_an_order_that_appears_after_the_count_turns_the_delete_into_a_deactivation(self):
        # No order existed when the references were counted, so the delete is
        # attempted, and the database refuses it because one showed up meanwhile.
        product = make_product()

        with refuse_delete_like_restrict():
            outcome = services.delete_or_deactivate(product)

        self.assertEqual(outcome, services.DeleteOutcome(deactivated=True, favorites_removed=0))
        self.assertFalse(Product.objects.get(pk=product.pk).is_active)

    def test_the_deactivation_after_a_refused_delete_writes_only_the_is_active_column(self):
        product = make_product(stock=12)
        Product.objects.filter(pk=product.pk).update(stock=99)

        with refuse_delete_like_restrict():
            services.delete_or_deactivate(product)

        stored = Product.objects.get(pk=product.pk)
        self.assertFalse(stored.is_active)
        self.assertEqual(stored.stock, 99)

    def test_the_delete_runs_inside_a_savepoint_that_is_rolled_back_when_it_fails(self):
        # Without the savepoint, Postgres would refuse every later statement of
        # the surrounding transaction, including the deactivation itself.
        product = make_product()

        with CaptureQueriesContext(connection) as queries, refuse_delete_like_restrict():
            services.delete_or_deactivate(product)

        statements = [query["sql"] for query in queries.captured_queries]
        self.assertTrue(any(sql.startswith("SAVEPOINT") for sql in statements))
        self.assertTrue(any(sql.startswith("ROLLBACK TO SAVEPOINT") for sql in statements))


class SaveProductTests(TestCase):
    fixtures = ["categories.json"]

    def valid_forms(self, product=None, spec=None, **spec_fields):
        """Return validated product and spec forms for the same submitted data."""
        data = {
            "name": "Arrachera",
            "category": Category.objects.first().pk,
            "price_per_kg": "320.00",
            "min_quantity_kg": "0",
            "stock": "5",
            "is_active": "on",
            **spec_fields,
        }
        product_form = ProductForm(data, instance=product)
        spec_form = CutSpecForm(data, instance=spec)
        self.assertTrue(product_form.is_valid(), product_form.errors)
        self.assertTrue(spec_form.is_valid(), spec_form.errors)
        return product_form, spec_form

    def test_the_product_is_saved_with_its_price_per_lb_derived(self):
        product = services.save_product(*self.valid_forms())

        product.refresh_from_db()
        self.assertEqual(product.price_per_lb, Decimal("145.15"))

    def test_no_spec_is_stored_when_nothing_was_filled_in(self):
        services.save_product(*self.valid_forms())

        self.assertFalse(CutSpec.objects.exists())

    def test_a_spec_is_stored_when_a_field_was_filled_in(self):
        product = services.save_product(*self.valid_forms(supplier="Rancho Sur"))

        self.assertEqual(CutSpec.objects.get(product=product).supplier, "Rancho Sur")

    def test_a_zero_counts_as_filled_in(self):
        product = services.save_product(*self.valid_forms(avg_piece_weight_kg="0"))

        self.assertEqual(CutSpec.objects.get(product=product).avg_piece_weight_kg, Decimal("0"))

    def test_an_existing_spec_is_updated_even_when_every_field_is_cleared(self):
        product = make_product()
        spec = CutSpec.objects.create(product=product, supplier="Rancho Sur")

        services.save_product(*self.valid_forms(product=product, spec=spec))

        spec.refresh_from_db()
        self.assertEqual(spec.supplier, "")


class ReadOnlyMirrorTests(SimpleTestCase):
    """`OrderItem` and `Favorite` belong to Supabase, so Django must refuse to write to them.

    SimpleTestCase forbids database queries, which also proves that every
    refusal happens before anything is sent to the database.
    """

    mirrors = (OrderItem, Favorite)

    def test_an_instance_cannot_be_saved(self):
        for model in self.mirrors:
            with self.subTest(model=model.__name__), self.assertRaises(ReadOnlyModelError):
                model(product_id=1).save()

    def test_an_instance_cannot_be_deleted(self):
        for model in self.mirrors:
            with self.subTest(model=model.__name__), self.assertRaises(ReadOnlyModelError):
                model(product_id=1).delete()

    def test_a_queryset_refuses_every_kind_of_write(self):
        for model in self.mirrors:
            writes = {
                "create": lambda model=model: model.objects.create(product_id=1),
                "bulk_create": lambda model=model: model.objects.bulk_create([model(product_id=1)]),
                "bulk_update": lambda model=model: model.objects.bulk_update([], ["product_id"]),
                "get_or_create": lambda model=model: model.objects.get_or_create(product_id=1),
                "update_or_create": lambda model=model: model.objects.update_or_create(
                    product_id=1
                ),
                "update": lambda model=model: model.objects.filter(product_id=1).update(
                    product_id=2
                ),
                "delete": lambda model=model: model.objects.filter(product_id=1).delete(),
            }
            for name, write in writes.items():
                with (
                    self.subTest(model=model.__name__, write=name),
                    self.assertRaises(ReadOnlyModelError),
                ):
                    write()

    def test_the_error_names_the_model(self):
        with self.assertRaisesMessage(ReadOnlyModelError, "OrderItem is read-only"):
            OrderItem(product_id=1).save()


class ProductAdminTests(TestCase):
    """The admin applies the rules of the panel through the services."""

    fixtures = ["categories.json"]

    @classmethod
    def setUpTestData(cls):
        cls.superuser = get_user_model().objects.create_superuser("admin")

    def setUp(self):
        self.product = make_product(stock=12)
        self.change_url = reverse("admin:inventory_product_change", args=[self.product.pk])
        self.delete_url = reverse("admin:inventory_product_delete", args=[self.product.pk])
        self.add_url = reverse("admin:inventory_product_add")
        self.changelist_url = reverse("admin:inventory_product_changelist")
        self.client.force_login(self.superuser)

    def form_data(self, **overrides):
        """Return admin form data that keeps the product as it is, except for the overrides."""
        return {
            "name": self.product.name,
            "category": self.product.category_id,
            "description": "",
            "price_per_kg": "549.00",
            "min_quantity_kg": "0",
            "stock": "12",
            "is_active": "on",
            "image_url": "",
            "metadata": "{}",
            # Management form of the cut spec inline. No spec row is submitted.
            "spec-TOTAL_FORMS": "0",
            "spec-INITIAL_FORMS": "0",
            "spec-MIN_NUM_FORMS": "0",
            "spec-MAX_NUM_FORMS": "1",
            **overrides,
        }

    def stored_product(self):
        return Product.objects.get(pk=self.product.pk)

    def delete_selected(self, *products):
        """Run the admin's bulk "delete selected" action, already confirmed."""
        return self.client.post(
            self.changelist_url,
            {
                "action": "delete_selected",
                "_selected_action": [product.pk for product in products],
                "post": "yes",
            },
        )

    def warnings(self, response):
        return [text for level, text in levels_and_texts(response) if level == "warning"]

    # price_per_lb

    def test_price_per_lb_is_shown_but_cannot_be_edited(self):
        response = self.client.get(self.change_url)

        self.assertIn("price_per_lb", response.context["adminform"].readonly_fields)
        self.assertNotContains(response, 'name="price_per_lb"')
        self.assertContains(response, "249.02")

    def test_a_submitted_price_per_lb_is_ignored(self):
        response = self.client.post(self.change_url, self.form_data(price_per_lb="1.00"))

        self.assertRedirects(response, self.changelist_url)
        self.assertEqual(self.stored_product().price_per_lb, Decimal("249.02"))

    # confirmation of a price or minimum quantity change

    def test_a_new_price_needs_confirmation(self):
        response = self.client.post(self.change_url, self.form_data(price_per_kg="600.00"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["adminform"].form.errors["confirm_price_change"],
            [
                "Este cambio necesita confirmación: el precio por kg pasa de $549.00 a $600.00. "
                "Marca la casilla «Confirmar cambio de precio o cantidad mínima» para guardarlo."
            ],
        )
        self.assertEqual(self.stored_product().price_per_kg, Decimal("549.00"))

    def test_a_new_minimum_quantity_needs_confirmation(self):
        response = self.client.post(self.change_url, self.form_data(min_quantity_kg="0.250"))

        self.assertEqual(response.status_code, 200)
        errors = response.context["adminform"].form.errors["confirm_price_change"]
        self.assertIn("la cantidad mínima pasa de 0.000 kg a 0.250 kg", errors[0])
        self.assertEqual(self.stored_product().min_quantity_kg, Decimal("0"))

    def test_the_message_names_both_fields_when_both_change(self):
        data = self.form_data(price_per_kg="600.00", min_quantity_kg="0.250")

        response = self.client.post(self.change_url, data)

        message = response.context["adminform"].form.errors["confirm_price_change"][0]
        self.assertIn("el precio por kg pasa de $549.00 a $600.00 y la cantidad mínima", message)

    def test_confirming_saves_the_change_and_derives_price_per_lb(self):
        data = self.form_data(price_per_kg="600.00", confirm_price_change="on")

        response = self.client.post(self.change_url, data)

        self.assertRedirects(response, self.changelist_url)
        stored = self.stored_product()
        self.assertEqual(stored.price_per_kg, Decimal("600.00"))
        self.assertEqual(stored.price_per_lb, Decimal("272.16"))

    def test_confirming_saves_a_minimum_quantity_change(self):
        data = self.form_data(min_quantity_kg="0.250", confirm_price_change="on")

        response = self.client.post(self.change_url, data)

        self.assertRedirects(response, self.changelist_url)
        self.assertEqual(self.stored_product().min_quantity_kg, Decimal("0.250"))

    def test_a_change_to_another_field_needs_no_confirmation(self):
        response = self.client.post(self.change_url, self.form_data(stock="20"))

        self.assertRedirects(response, self.changelist_url)
        self.assertEqual(self.stored_product().stock, 20)

    def test_the_same_price_written_differently_needs_no_confirmation(self):
        response = self.client.post(self.change_url, self.form_data(price_per_kg="549"))

        self.assertRedirects(response, self.changelist_url)

    def test_an_invalid_price_shows_its_own_error_and_not_the_confirmation(self):
        response = self.client.post(self.change_url, self.form_data(price_per_kg="abc"))

        self.assertEqual(response.status_code, 200)
        errors = response.context["adminform"].form.errors
        self.assertIn("price_per_kg", errors)
        self.assertNotIn("confirm_price_change", errors)

    def test_the_change_page_has_the_confirmation_checkbox(self):
        response = self.client.get(self.change_url)

        self.assertContains(response, 'name="confirm_price_change"')

    def test_a_new_product_needs_no_confirmation_and_has_no_checkbox(self):
        self.assertNotContains(self.client.get(self.add_url), "confirm_price_change")

        data = self.form_data(name="Arrachera", price_per_kg="320.00")
        response = self.client.post(self.add_url, data)

        self.assertRedirects(response, self.changelist_url)
        self.assertEqual(Product.objects.get(name="Arrachera").price_per_lb, Decimal("145.15"))

    # delete or deactivate

    def test_deleting_a_product_without_orders_removes_it(self):
        response = self.client.post(self.delete_url, {"post": "yes"})

        self.assertRedirects(response, self.changelist_url)
        self.assertFalse(Product.objects.filter(pk=self.product.pk).exists())
        self.assertEqual(self.warnings(response), [])

    def test_deleting_a_product_with_orders_deactivates_it_and_says_so(self):
        insert_order_item(self.product)

        response = self.client.post(self.delete_url, {"post": "yes"})

        self.assertRedirects(response, self.changelist_url)
        self.assertFalse(self.stored_product().is_active)
        self.assertEqual(
            self.warnings(response),
            [
                '"Rib Eye" tiene pedidos registrados, así que se desactivó '
                "en lugar de eliminarse para conservar el historial."
            ],
        )

    def test_delete_selected_deactivates_only_the_products_with_orders(self):
        insert_order_item(self.product)
        without_orders = make_product("T-Bone")

        response = self.delete_selected(self.product, without_orders)

        self.assertRedirects(response, self.changelist_url)
        self.assertFalse(self.stored_product().is_active)
        self.assertFalse(Product.objects.filter(pk=without_orders.pk).exists())
        self.assertEqual(
            self.warnings(response),
            [
                '"Rib Eye" tiene pedidos registrados, así que se desactivó '
                "en lugar de eliminarse para conservar el historial."
            ],
        )

    def test_delete_selected_names_every_deactivated_product(self):
        other = make_product("T-Bone")
        insert_order_item(self.product)
        insert_order_item(other)

        response = self.delete_selected(self.product, other)

        self.assertEqual(
            self.warnings(response),
            [
                '"Rib Eye", "T-Bone" tienen pedidos registrados, así que se desactivaron '
                "en lugar de eliminarse para conservar el historial."
            ],
        )
        self.assertEqual(Product.objects.filter(is_active=False).count(), 2)

    def test_delete_selected_removes_products_without_orders_without_a_warning(self):
        other = make_product("T-Bone")

        response = self.delete_selected(self.product, other)

        self.assertRedirects(response, self.changelist_url)
        self.assertFalse(Product.objects.exists())
        self.assertEqual(self.warnings(response), [])


class FractionalStockTests(TestCase):
    """The stock is numeric(10,3) in the store (A1): kilos with grams, kept as they are."""

    fixtures = ["categories.json"]

    @classmethod
    def setUpTestData(cls):
        cls.product = Product.objects.create(
            category=Category.objects.first(),
            name="Arrachera",
            price_per_kg=Decimal("320.00"),
            stock=Decimal("7.5"),
        )

    def setUp(self):
        self.url = reverse("inventory:update", args=[self.product.pk])
        sign_in_as_panel_admin(self.client)

    def post_data(self, **overrides):
        return {
            "name": "Arrachera",
            "category": self.product.category_id,
            "price_per_kg": "320.00",
            "min_quantity_kg": "0",
            "stock": "7.5",
            "is_active": "on",
            **overrides,
        }

    def test_editing_a_product_keeps_a_stock_with_grams(self):
        self.client.post(self.url, self.post_data(name="Arrachera marinada"))

        self.assertEqual(Product.objects.get(pk=self.product.pk).stock, Decimal("7.500"))

    def test_the_form_takes_grams_and_shows_the_stock_without_trailing_zeros(self):
        self.client.post(self.url, self.post_data(stock="2.125"))

        self.assertEqual(Product.objects.get(pk=self.product.pk).stock, Decimal("2.125"))
        html = self.client.get(self.url).content.decode()
        self.assertRegex(html, r'name="stock"[^>]*value="2\.125"|value="2\.125"[^>]*name="stock"')
        self.assertRegex(html, r'name="stock"[^>]*step="0\.001"|step="0\.001"[^>]*name="stock"')


PHOTO_PREFIX = "http://supabase.test/storage/v1/object/public/product-images/"


class ProductPhotoTests(TestCase):
    """The browser uploads the photo; the product form only accepts its address and keeps it."""

    fixtures = ["categories.json"]

    @classmethod
    def setUpTestData(cls):
        cls.product = Product.objects.create(
            category=Category.objects.first(),
            name="New York",
            price_per_kg=Decimal("549.00"),
            stock=12,
            image_url="/img/products/old.webp",
        )

    def setUp(self):
        self.update_url = reverse("inventory:update", args=[self.product.pk])
        self.create_url = reverse("inventory:create")
        sign_in_as_panel_admin(self.client)

    def post_data(self, **overrides):
        return {
            "name": self.product.name,
            "category": self.product.category_id,
            "price_per_kg": "549.00",
            "min_quantity_kg": "0",
            "stock": "12",
            "is_active": "on",
            "image_url": "/img/products/old.webp",
            **overrides,
        }

    def stored(self):
        return Product.objects.get(pk=self.product.pk)

    def bucket_url(self, product_id=None, name="3f2a9c1e.webp"):
        return f"{PHOTO_PREFIX}{product_id or self.product.pk}/{name}"

    def test_the_edit_page_carries_what_the_browser_needs_to_upload(self):
        html = self.client.get(self.update_url).content.decode()
        root = re.search(r"<div[^>]*id=\"foto-producto\"[^>]*>", html)

        self.assertIsNotNone(root, html)
        tag = unescape(root.group(0))
        self.assertIn('data-supabase-url="http://supabase.test"', tag)
        self.assertIn('data-supabase-key="sb_publishable_only_for_tests"', tag)
        self.assertIn(f'data-producto="{self.product.pk}"', tag)
        self.assertIn('data-bucket="product-images"', tag)
        self.assertIn('data-supabase-js="/static/tienda/vendor/supabase-js', tag)
        self.assertIn('src="/static/panel/foto.js', html)
        self.assertIn('accept="image/jpeg,image/png,image/webp,image/avif"', html)
        self.assertIn("/img/products/old.webp", html)

    def test_the_form_no_longer_sends_a_file_to_django(self):
        html = self.client.get(self.update_url).content.decode()

        self.assertNotIn('enctype="multipart/form-data"', html)
        self.assertNotIn('name="photo"', html)
        self.assertNotIn("photo", ProductForm().fields)

    def test_a_new_product_is_told_to_save_before_adding_a_photo(self):
        html = self.client.get(self.create_url).content.decode()

        self.assertNotIn('id="foto-producto"', html)
        self.assertIn("Guarda el producto para poder subir su foto", html)

    def test_the_address_of_an_uploaded_photo_of_this_product_is_saved(self):
        url = self.bucket_url()
        response = self.client.post(self.update_url, self.post_data(image_url=url))

        self.assertRedirects(response, reverse("inventory:detail", args=[self.product.pk]))
        self.assertEqual(self.stored().image_url, url)

    def test_a_path_of_the_store_is_still_accepted(self):
        response = self.client.post(
            self.update_url, self.post_data(image_url="img/products/nuevo.webp")
        )

        self.assertRedirects(response, reverse("inventory:detail", args=[self.product.pk]))
        self.assertEqual(self.stored().image_url, "/img/products/nuevo.webp")

    def test_an_empty_address_clears_the_photo(self):
        self.client.post(self.update_url, self.post_data(image_url=""))

        self.assertEqual(self.stored().image_url, "")

    def assertRefused(self, response, text):
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, text)
        self.assertEqual(self.stored().image_url, "/img/products/old.webp")

    def test_the_photo_of_another_product_is_refused(self):
        url = self.bucket_url(product_id=self.product.pk + 1)
        self.assertRefused(
            self.client.post(self.update_url, self.post_data(image_url=url)),
            "no es de este producto",
        )

    def test_addresses_outside_the_store_and_the_bucket_are_refused(self):
        for url in (
            "https://evil.example/a.webp",
            "javascript:alert(1)",
            "//evil.example/a.webp",
            "/img/../../etc/passwd",
            f"{PHOTO_PREFIX}{self.product.pk}/a.gif",
        ):
            with self.subTest(url=url):
                self.assertRefused(
                    self.client.post(self.update_url, self.post_data(image_url=url)),
                    "no es de este producto",
                )

    def test_a_new_product_cannot_take_a_bucket_address(self):
        data = self.post_data(name="Ribeye", image_url=self.bucket_url(product_id=999))
        response = self.client.post(self.create_url, data)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Product.objects.filter(name="Ribeye").exists())

    def test_an_old_address_left_untouched_is_not_checked_again(self):
        Product.objects.filter(pk=self.product.pk).update(image_url="https://cdn.example/a.png")
        response = self.client.post(
            self.update_url, self.post_data(image_url="https://cdn.example/a.png", name="Otro")
        )

        self.assertRedirects(response, reverse("inventory:detail", args=[self.product.pk]))
        self.assertEqual(self.stored().name, "Otro")

    def test_a_new_photo_travels_through_the_price_confirmation(self):
        url = self.bucket_url()
        response = self.client.post(
            self.update_url, self.post_data(image_url=url, price_per_kg="600.00")
        )
        self.assertTemplateUsed(response, "inventory/product_confirm_price_change.html")
        self.assertContains(response, url)

        self.client.post(
            self.update_url, self.post_data(image_url=url, price_per_kg="600.00", confirm="1")
        )
        self.assertEqual(self.stored().image_url, url)
        self.assertEqual(self.stored().price_per_kg, Decimal("600.00"))

    def test_an_anonymous_visitor_or_a_customer_cannot_change_the_photo(self):
        insert_profile(uuid.uuid4(), "customer")
        for client in (Client(), Client()):
            response = client.post(self.update_url, self.post_data(image_url=self.bucket_url()))
            self.assertRedirects(response, reverse("panel:acceso"), fetch_redirect_response=False)
        self.assertEqual(self.stored().image_url, "/img/products/old.webp")

    def test_a_post_without_the_csrf_token_is_refused(self):
        strict = Client(enforce_csrf_checks=True)
        sign_in_as_panel_admin(strict)
        response = strict.post(self.update_url, self.post_data(image_url=self.bucket_url()))

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.stored().image_url, "/img/products/old.webp")

    def test_no_server_secret_reaches_the_page(self):
        html = self.client.get(self.update_url).content.decode()

        self.assertNotIn(settings.SECRET_KEY, html)
        self.assertNotIn(settings.SUPABASE_JWT_SECRET, html)
        self.assertNotIn("service_role", html.lower())


class ProductFormStockLedgerTests(TestCase):
    """Chato, 2026-11-27: the general form saved `products.stock` without a ledger row and could
    overwrite a sale made after the form was opened. Every stock change of the form now goes
    through `inventory.stock` (row lock plus a `stock_movements` row), and what the admin typed is
    applied as the difference from the stock the form showed."""

    fixtures = ["categories.json"]

    @classmethod
    def setUpTestData(cls):
        cls.product = Product.objects.create(
            category=Category.objects.first(),
            name="Picaña",
            price_per_kg=Decimal("420.00"),
            stock=Decimal("12"),
        )

    def setUp(self):
        self.url = reverse("inventory:update", args=[self.product.pk])
        sign_in_as_panel_admin(self.client)

    def post_data(self, **overrides):
        return {
            "name": self.product.name,
            "category": self.product.category_id,
            "price_per_kg": "420.00",
            "min_quantity_kg": "0",
            "stock": "12",
            "stock_seen": "12",
            "is_active": "on",
            **overrides,
        }

    def stock(self):
        return Product.objects.get(pk=self.product.pk).stock

    def movements(self):
        return list(
            StockMovement.objects.filter(product_id=self.product.pk).values_list("delta", "reason")
        )

    def test_the_form_carries_the_stock_it_showed(self):
        html = self.client.get(self.url).content.decode()

        self.assertRegex(html, r'name="stock_seen"[^>]*value="12"|value="12"[^>]*name="stock_seen"')

    def test_a_stock_change_writes_its_ledger_row(self):
        response = self.client.post(self.url, self.post_data(stock="15"))

        self.assertRedirects(response, reverse("inventory:detail", args=[self.product.pk]))
        self.assertEqual(self.stock(), Decimal("15"))
        self.assertEqual(self.movements(), [(Decimal("3.000"), "adjustment")])

    def test_saving_other_fields_writes_no_ledger_row(self):
        self.client.post(self.url, self.post_data(name="Picaña premium"))

        self.assertEqual(self.stock(), Decimal("12"))
        self.assertEqual(self.movements(), [])

    def test_a_sale_made_while_the_form_was_open_is_not_overwritten(self):
        # The race: the form opened with 12; a sale takes 2 before the admin saves 15.
        Product.objects.filter(pk=self.product.pk).update(stock=Decimal("10"))

        self.client.post(self.url, self.post_data(stock="15", stock_seen="12"))

        self.assertEqual(self.stock(), Decimal("13"))
        self.assertEqual(self.movements(), [(Decimal("3.000"), "adjustment")])

    def test_an_untouched_stock_keeps_a_sale_made_while_the_form_was_open(self):
        Product.objects.filter(pk=self.product.pk).update(stock=Decimal("10"))

        self.client.post(self.url, self.post_data(name="Picaña premium", stock_seen="12"))

        self.assertEqual(self.stock(), Decimal("10"))
        self.assertEqual(Product.objects.get(pk=self.product.pk).name, "Picaña premium")

    def test_a_removal_larger_than_what_is_left_is_refused_and_saves_nothing(self):
        Product.objects.filter(pk=self.product.pk).update(stock=Decimal("1"))

        response = self.client.post(
            self.url, self.post_data(stock="2", stock_seen="12", name="No se guarda")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "existencia cambió")
        self.assertEqual(self.stock(), Decimal("1"))
        self.assertEqual(Product.objects.get(pk=self.product.pk).name, "Picaña")
        self.assertEqual(self.movements(), [])

    def test_a_new_product_records_its_opening_stock(self):
        data = self.post_data(name="Vacío", stock="4.5")
        data.pop("stock_seen")
        self.client.post(reverse("inventory:create"), data)

        created = Product.objects.get(name="Vacío")
        self.assertEqual(created.stock, Decimal("4.5"))
        self.assertEqual(
            list(
                StockMovement.objects.filter(product_id=created.pk).values_list("delta", flat=True)
            ),
            [Decimal("4.500")],
        )
