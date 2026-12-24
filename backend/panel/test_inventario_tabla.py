"""Inventario with Productos y precios in one table (T15a, round 2).

Eduardo: "inventario sería lo mismo que productos y precios… para no hacer ni dos vistas ni dos
tablas… también pueda editar dentro de la misma tabla… scroll infinito… hasta terminar los 53
productos". One row per product; the price and the stock are edited in the row, through the
services the product form and the stock forms already use; the rows come in pages of 20 that a
script appends and a plain link walks without it.
"""

import re
from decimal import Decimal

from django.contrib.messages import get_messages
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from inventory.models import Category, Product, price_per_lb_for
from panel.metrics import LOW_STOCK_THRESHOLD
from panel.tests import sign_in_as_panel_admin
from ventas.models import StockMovement

PAGE = 20


def rows_of(html):
    """The product rows of a page or of a partial: {product id: row html}."""
    return {
        int(match.group(1)): match.group(0)
        for match in re.finditer(r'<tr[^>]*id="p-(\d+)".*?</tr>', html, flags=re.S)
    }


def make(category, name, price="100.00", stock="10", **fields):
    price = Decimal(price)
    return Product.objects.create(
        category=category,
        name=name,
        price_per_kg=price,
        price_per_lb=price_per_lb_for(price),
        stock=Decimal(stock),
        **fields,
    )


class TablaCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.res = Category.objects.create(name="Res", slug="res")
        cls.pollo_cat = Category.objects.create(name="Pollo", slug="pollo")
        cls.arrachera = make(
            cls.res, "Arrachera", "400.00", "12.500", image_url="/img/products/arrachera.webp"
        )
        cls.molida = make(cls.res, "Molida", "140.00", "3.000")
        cls.agotado = make(cls.res, "Costilla", "180.00", "0")
        cls.pollo = make(
            cls.pollo_cat,
            "Pollo entero",
            "90.00",
            "30",
            price_unit="piece",
            sale_modes=["pieces"],
        )
        cls.retirado = make(cls.pollo_cat, "Pechuga retirada", "99.00", "8", is_active=False)

    def setUp(self):
        sign_in_as_panel_admin(self.client)
        self.url = reverse("panel:inventario")

    def get(self, **params):
        return self.client.get(self.url, params)

    def html(self, **params):
        return self.get(**params).content.decode()

    def said(self, response):
        return [(m.level_tag, m.message) for m in get_messages(response.wsgi_request)]


class OneTableTests(TablaCase):
    def test_every_product_is_one_row_with_photo_name_mode_price_and_stock(self):
        rows = rows_of(self.html())

        self.assertEqual(
            set(rows),
            {p.pk for p in (self.arrachera, self.molida, self.agotado, self.pollo, self.retirado)},
        )
        row = rows[self.arrachera.pk]
        self.assertIn("Arrachera", row)
        self.assertIn("/img/products/arrachera.webp", row)
        self.assertRegex(row, r'<img[^>]*src="[^"]*/img/products/arrachera\.webp"')
        self.assertIn("por peso", row)
        self.assertRegex(row, r'name="price"[^>]*value="400\.00"')
        self.assertIn("12.5", row)

    def test_the_photo_comes_from_the_store_origin(self):
        row = rows_of(self.html())[self.arrachera.pk]

        self.assertRegex(row, r'<img[^>]*src="http://[^"/]+/img/products/arrachera\.webp"')

    def test_a_product_without_a_photo_gets_its_initials(self):
        row = rows_of(self.html())[self.molida.pk]

        self.assertNotIn("<img", row)
        self.assertRegex(row, r">\s*M\s*<")

    def test_the_sale_mode_is_said_in_words(self):
        rows = rows_of(self.html())

        self.assertIn("por pieza", rows[self.pollo.pk])
        self.assertIn("por peso", rows[self.molida.pk])

    def test_each_row_links_to_the_full_edit_page(self):
        row = rows_of(self.html())[self.arrachera.pk]

        self.assertIn(f'href="{reverse("inventory:update", args=[self.arrachera.pk])}"', row)
        self.assertIn(f'href="{reverse("inventory:detail", args=[self.arrachera.pk])}"', row)

    def test_the_page_is_a_single_table_in_the_panel_frame(self):
        html = self.html()

        self.assertTemplateUsed(self.get(), "panel/base.html")
        self.assertEqual(html.count('data-table="productos"'), 1)
        self.assertRegex(html, r"<h1[^>]*>\s*Inventario\s*</h1>")
        self.assertIn('href="/static/panel/inventario.css"', html)
        self.assertIn('src="/static/panel/inventario.js"', html)

    def test_the_page_has_no_inline_style_or_script(self):
        html = self.html()

        for forbidden in (" style=", " onclick=", "javascript:"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, html)
        self.assertEqual(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", html), [])

    def test_a_product_name_is_escaped(self):
        make(self.res, "<img src=x onerror=alert(1)>")

        html = self.html()

        self.assertNotIn("<img src=x", html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", html)

    def test_search_and_category_narrow_the_rows(self):
        self.assertEqual(set(rows_of(self.html(q="arra"))), {self.arrachera.pk})
        self.assertEqual(
            set(rows_of(self.html(category=self.pollo_cat.pk))), {self.pollo.pk, self.retirado.pk}
        )

    def test_a_category_that_is_not_a_number_is_ignored(self):
        for value in ("²", "abc"):
            with self.subTest(category=value):
                response = self.get(category=value)

                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(rows_of(response.content.decode())), 5)

    def test_no_match_says_so(self):
        self.assertIn("Ningún producto coincide", self.html(q="no existe"))

    def test_a_customer_never_sees_it(self):
        self.client.logout()

        self.assertEqual(self.get().status_code, 302)

    def test_the_rows_cost_the_same_queries_whatever_the_number_of_products(self):
        with CaptureQueriesContext(connection) as few:
            self.get()
        for i in range(12):
            make(self.res, f"Extra {i:02d}")

        with CaptureQueriesContext(connection) as many:
            self.get()

        self.assertEqual(len(many), len(few))


class MeterTests(TablaCase):
    def meter(self, product):
        return re.search(r'<div class="inv-medidor"[^>]*>', rows_of(self.html())[product.pk]).group(
            0
        )

    def test_the_meter_changes_with_the_level_and_the_level_is_also_text(self):
        rows = rows_of(self.html())

        self.assertIn('data-estado="agotado"', self.meter(self.agotado))
        self.assertIn("Sin stock", rows[self.agotado.pk])
        self.assertIn('data-estado="bajo"', self.meter(self.molida))
        self.assertIn("Stock bajo", rows[self.molida.pk])
        self.assertIn('data-estado="ok"', self.meter(self.arrachera))
        self.assertIn("12.5", rows[self.arrachera.pk])

    def test_low_follows_the_same_threshold_as_the_home(self):
        Product.objects.filter(pk=self.arrachera.pk).update(stock=LOW_STOCK_THRESHOLD)
        Product.objects.filter(pk=self.pollo.pk).update(stock=LOW_STOCK_THRESHOLD + 1)

        self.assertIn('data-estado="bajo"', self.meter(self.arrachera))
        self.assertIn('data-estado="ok"', self.meter(self.pollo))

    def test_the_meter_never_overflows(self):
        Product.objects.filter(pk=self.pollo.pk).update(stock=Decimal("5000"))

        self.assertRegex(self.meter(self.pollo), r'data-nivel="10"')


class StatsTests(TablaCase):
    def test_the_tiles_count_products_low_stock_out_of_stock_and_the_value(self):
        html = self.html()

        def tile(name):
            return re.search(rf'data-stat="{name}"[^>]*>(.*?)</div>', html, re.S).group(1)

        text = lambda s: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).strip()  # noqa: E731
        self.assertIn("4", text(tile("productos")))  # four active products
        self.assertIn("1", text(tile("bajo")))  # Molida (3); Costilla is out, not low
        self.assertIn("1", text(tile("agotado")))  # Costilla
        # 12.5*400 + 3*140 + 0*180 + 30*90 = 5000 + 420 + 0 + 2700; the retired one is left out.
        self.assertIn("$8,120", text(tile("valor")))

    def test_the_stats_do_not_follow_the_search(self):
        html = self.html(q="arra")

        self.assertRegex(html, r'(?s)data-stat="productos"[^>]*>.*?4')


class InfiniteScrollTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cat = Category.objects.create(name="Res", slug="res")
        Product.objects.bulk_create(
            Product(
                category=cat,
                name=f"Producto {i:02d}",
                price_per_kg=Decimal("100.00"),
                price_per_lb=price_per_lb_for(Decimal("100.00")),
                stock=Decimal("10"),
            )
            for i in range(1, 54)
        )

    def setUp(self):
        sign_in_as_panel_admin(self.client)
        self.url = reverse("panel:inventario")

    def test_the_server_draws_the_first_20_of_53(self):
        html = self.client.get(self.url).content.decode()

        self.assertEqual(len(rows_of(html)), PAGE)
        table = "".join(rows_of(html).values())
        self.assertIn("Producto 01", table)
        self.assertNotIn("Producto 21", table)
        self.assertRegex(html, r"<span data-contador>20</span> de 53")

    def test_without_a_script_a_plain_link_goes_to_the_next_page(self):
        html = self.client.get(self.url).content.decode()

        nav = re.search(r'<nav[^>]*data-siguiente="([^"]*)"[^>]*>(.*?)</nav>', html, re.S)
        self.assertEqual(nav.group(1), "/panel/inventario/?page=2")
        self.assertIn('href="/panel/inventario/?page=2"', nav.group(2))

    def test_a_partial_returns_only_the_next_rows(self):
        response = self.client.get(self.url, {"page": 2, "partial": 1})
        html = response.content.decode()

        self.assertEqual(len(rows_of(html)), PAGE)
        self.assertIn("Producto 21", html)
        self.assertIn("Producto 40", html)
        self.assertNotIn("<html", html)
        self.assertNotIn("<table", html)
        self.assertEqual(response.headers["X-Siguiente"], "/panel/inventario/?page=3&partial=1")

    def test_the_last_partial_has_the_remaining_rows_and_no_next_page(self):
        response = self.client.get(self.url, {"page": 3, "partial": 1})

        self.assertEqual(len(rows_of(response.content.decode())), 13)
        self.assertNotIn("X-Siguiente", response.headers)

    def test_past_the_end_a_partial_is_empty_and_never_repeats_the_last_page(self):
        response = self.client.get(self.url, {"page": 4, "partial": 1})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(rows_of(response.content.decode()), {})

    def test_the_pages_never_repeat_a_product(self):
        seen = []
        for page in (1, 2, 3):
            html = self.client.get(self.url, {"page": page}).content.decode()
            seen += list(rows_of(html))

        self.assertEqual(len(seen), 53)
        self.assertEqual(len(set(seen)), 53)

    def test_the_filters_survive_the_next_link(self):
        response = self.client.get(self.url, {"q": "Producto", "page": 1, "partial": 1})

        following = "/panel/inventario/?q=Producto&page=2&partial=1"
        self.assertEqual(response.headers["X-Siguiente"], following)

    def test_a_partial_needs_the_session_like_the_page(self):
        self.client.logout()

        self.assertEqual(self.client.get(self.url, {"page": 2, "partial": 1}).status_code, 302)


class OldListRedirectTests(TablaCase):
    def test_the_old_productos_y_precios_url_redirects_to_inventario(self):
        response = self.client.get(reverse("inventory:list"))

        self.assertRedirects(response, self.url, fetch_redirect_response=False)

    def test_the_search_the_category_and_the_page_go_along(self):
        response = self.client.get(
            reverse("inventory:list"), {"q": "arra", "category": 3, "page": 2}
        )

        self.assertEqual(response.headers["Location"], f"{self.url}?q=arra&category=3&page=2")

    def test_it_is_still_guarded(self):
        self.client.logout()

        response = self.client.get(reverse("inventory:list"))

        self.assertRedirects(response, reverse("panel:acceso"), fetch_redirect_response=False)

    def test_detail_create_update_and_delete_keep_their_routes(self):
        pk = self.arrachera.pk

        self.assertEqual(reverse("inventory:detail", args=[pk]), f"/panel/productos/{pk}/")
        self.assertEqual(reverse("inventory:create"), "/panel/productos/nuevo/")
        self.assertEqual(reverse("inventory:update", args=[pk]), f"/panel/productos/{pk}/editar/")
        self.assertEqual(reverse("inventory:delete", args=[pk]), f"/panel/productos/{pk}/eliminar/")
        for name in ("detail", "update", "delete"):
            self.assertEqual(
                self.client.get(reverse(f"inventory:{name}", args=[pk])).status_code, 200
            )

    def test_the_menu_page_has_no_second_products_entry(self):
        html = self.client.get(reverse("panel:mas")).content.decode()

        self.assertIn(self.url, html)
        self.assertNotIn('href="/panel/productos/"', html)


class InlinePriceTests(TablaCase):
    def post(self, product, price, **extra):
        return self.client.post(
            reverse("inventory:price", args=[product.pk]), {"price": price, **extra}
        )

    def price(self, product):
        return Product.objects.get(pk=product.pk).price_per_kg

    def test_a_new_price_is_not_saved_until_it_is_confirmed(self):
        response = self.post(self.arrachera, "420.00", next="/panel/inventario/?page=1")

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "inventory/product_confirm_price_change.html")
        self.assertEqual(self.price(self.arrachera), Decimal("400.00"))
        self.assertContains(response, "420")
        # What the confirmation sends back, so confirming saves the same thing.
        self.assertContains(response, 'name="price" value="420.00"')
        self.assertContains(response, 'name="confirm" value="1"')
        self.assertContains(response, 'name="next" value="/panel/inventario/?page=1"')

    def test_confirming_saves_it_and_goes_back_to_the_row(self):
        response = self.post(
            self.arrachera, "420.00", confirm="1", next="/panel/inventario/?page=2"
        )

        self.assertRedirects(
            response,
            f"/panel/inventario/?page=2#p-{self.arrachera.pk}",
            fetch_redirect_response=False,
        )
        self.assertEqual(self.price(self.arrachera), Decimal("420.00"))
        self.assertEqual(
            Product.objects.get(pk=self.arrachera.pk).price_per_lb,
            price_per_lb_for(Decimal("420.00")),
        )
        self.assertEqual([lvl for lvl, _ in self.said(response)], ["success"])

    def test_saving_a_price_leaves_the_rest_of_the_product_and_the_stock_alone(self):
        before = Product.objects.get(pk=self.arrachera.pk)

        self.post(self.arrachera, "420.00", confirm="1")

        after = Product.objects.get(pk=self.arrachera.pk)
        for field in (
            "name",
            "category_id",
            "stock",
            "price_unit",
            "min_quantity_kg",
            "image_url",
            "is_active",
            "sale_modes",
        ):
            with self.subTest(field=field):
                self.assertEqual(getattr(after, field), getattr(before, field))
        # The product form turns an empty description into "", and so does this path.
        self.assertEqual(after.description or "", before.description or "")
        self.assertFalse(StockMovement.objects.filter(product=self.arrachera).exists())

    def test_the_same_price_saves_nothing_and_asks_nothing(self):
        response = self.post(self.arrachera, "400.00")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.price(self.arrachera), Decimal("400.00"))
        self.assertEqual([lvl for lvl, _ in self.said(response)], ["info"])

    def test_a_price_that_is_not_valid_is_refused_with_a_message(self):
        for value in ("", "abc", "0", "-5"):
            with self.subTest(price=value):
                response = self.post(self.arrachera, value, confirm="1")

                self.assertEqual(response.status_code, 302)
                self.assertEqual(self.price(self.arrachera), Decimal("400.00"))
                self.assertEqual(self.said(response)[-1][0], "error")

    def test_the_price_of_a_piece_product_is_the_price_of_the_piece(self):
        self.post(self.pollo, "95.00", confirm="1")

        self.assertEqual(self.price(self.pollo), Decimal("95.00"))
        self.assertEqual(Product.objects.get(pk=self.pollo.pk).price_unit, "piece")

    def test_a_cut_spec_is_kept_as_it_was(self):
        from inventory.models import CutSpec

        CutSpec.objects.create(product=self.arrachera, avg_piece_weight_kg=Decimal("0.25"))

        self.post(self.arrachera, "420.00", confirm="1")

        spec = CutSpec.objects.get(product=self.arrachera)
        self.assertEqual(spec.avg_piece_weight_kg, Decimal("0.25"))

    def test_an_unknown_product_is_a_404(self):
        response = self.client.post(reverse("inventory:price", args=[99999]), {"price": "1"})

        self.assertEqual(response.status_code, 404)

    def test_only_post_is_allowed(self):
        self.assertEqual(
            self.client.get(reverse("inventory:price", args=[self.arrachera.pk])).status_code, 405
        )

    def test_a_customer_cannot_change_a_price(self):
        self.client.logout()

        response = self.post(self.arrachera, "1.00", confirm="1")

        self.assertRedirects(response, reverse("panel:acceso"), fetch_redirect_response=False)
        self.assertEqual(self.price(self.arrachera), Decimal("400.00"))

    def test_a_post_without_the_csrf_token_is_refused(self):
        client = Client(enforce_csrf_checks=True)
        sign_in_as_panel_admin(client)

        response = client.post(
            reverse("inventory:price", args=[self.arrachera.pk]),
            {"price": "1.00", "confirm": "1"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.price(self.arrachera), Decimal("400.00"))

    def test_next_never_leaves_the_inventario(self):
        for target in (
            "https://evil.example/",
            "//evil.example/",
            "/panel/clientes/",
            "javascript:1",
        ):
            with self.subTest(next=target):
                response = self.post(self.arrachera, "400.00", next=target)

                self.assertEqual(response.headers["Location"], self.url + f"#p-{self.arrachera.pk}")


class CategoryListTests(TablaCase):
    """A phone has no room for every category in a row, so there they are a list of the search."""

    def options(self, **params):
        form = re.search(
            r'<form[^>]*class="inv-buscar".*?</form>', self.html(**params), re.S
        ).group()
        listed = re.search(r'<select[^>]*name="category".*?</select>', form, re.S).group(0)
        return form, re.findall(r'<option value="(\d*)"( selected)?>([^<]+)</option>', listed)

    def test_the_search_carries_the_categories_and_the_one_in_use(self):
        category = self.molida.category_id
        form, options = self.options(category=category)

        self.assertEqual(options[0], ("", "", "Todas las categorías"))
        self.assertEqual([value for value, chosen, _ in options if chosen], [str(category)])
        self.assertEqual(form.count('name="category"'), 1)

    def test_without_a_filter_no_category_is_marked(self):
        _, options = self.options()

        self.assertGreater(len(options), 1)
        self.assertEqual([value for value, chosen, _ in options if chosen], [])


class InlineStockTests(TablaCase):
    def post(self, name, data):
        return self.client.post(reverse(name), data)

    def stock(self, product):
        return Product.objects.get(pk=product.pk).stock

    def test_the_row_has_a_receive_and_a_count_form_wired_to_the_existing_endpoints(self):
        row = rows_of(self.html())[self.molida.pk]

        receive = re.search(r'<form[^>]*data-form="inv_recibir".*?</form>', row, re.S).group(0)
        count = re.search(r'<form[^>]*data-form="inv_conteo".*?</form>', row, re.S).group(0)
        self.assertIn(f'action="{reverse("panel:inv_recibir")}"', receive)
        self.assertIn(f'name="product_id" value="{self.molida.pk}"', receive)
        self.assertIn("csrfmiddlewaretoken", receive)
        # «Stock +» opens both: add what arrived, or correct the total (Eduardo, 2026-12-22).
        self.assertRegex(row, r"(?s)<summary[^>]*>.*?Stock \+.*?data-form=\"inv_recibir\"")
        self.assertRegex(count, r'name="reason"[^>]*required')
        self.assertIn(f'action="{reverse("panel:inv_conteo")}"', count)
        self.assertIn("Corregir el total", count)

    def test_receiving_in_the_row_adds_to_the_stock_and_writes_the_ledger(self):
        response = self.post(
            "panel:inv_recibir",
            {
                "product_id": self.molida.pk,
                "qty": "4",
                "next": "/panel/inventario/?page=2",
            },
        )

        self.assertRedirects(
            response,
            f"/panel/inventario/?page=2#p-{self.molida.pk}",
            fetch_redirect_response=False,
        )
        self.assertEqual(self.stock(self.molida), Decimal("7.000"))
        movement = StockMovement.objects.get(product=self.molida)
        self.assertEqual(movement.delta, Decimal("4.000"))

    def test_counting_in_the_row_sets_the_stock_with_its_reason(self):
        self.post(
            "panel:inv_conteo",
            {"product_id": self.molida.pk, "qty": "2.5", "reason": "Mostrador", "next": self.url},
        )

        self.assertEqual(self.stock(self.molida), Decimal("2.500"))
        self.assertIn("Mostrador", StockMovement.objects.get(product=self.molida).note)

    def test_a_count_without_a_reason_is_still_refused(self):
        response = self.post(
            "panel:inv_conteo", {"product_id": self.molida.pk, "qty": "2", "reason": " "}
        )

        self.assertEqual(self.stock(self.molida), Decimal("3.000"))
        self.assertEqual([lvl for lvl, _ in self.said(response)], ["error"])

    def test_pieces_stay_whole_numbers(self):
        self.post("panel:inv_recibir", {"product_id": self.pollo.pk, "qty": "2.5"})

        self.assertEqual(self.stock(self.pollo), Decimal("30"))

    def test_next_is_only_followed_inside_the_inventario(self):
        for target in ("https://evil.example/", "//evil.example/", "/panel/clientes/"):
            with self.subTest(next=target):
                response = self.post(
                    "panel:inv_recibir",
                    {"product_id": self.molida.pk, "qty": "1", "next": target},
                )

                self.assertEqual(response.headers["Location"], self.url + f"#p-{self.molida.pk}")

    def test_without_next_the_answer_goes_to_the_page_as_before(self):
        response = self.post("panel:inv_recibir", {"product_id": self.molida.pk, "qty": "1"})

        self.assertRedirects(response, self.url, fetch_redirect_response=False)

    def test_a_post_without_the_csrf_token_is_refused(self):
        client = Client(enforce_csrf_checks=True)
        sign_in_as_panel_admin(client)

        response = client.post(
            reverse("panel:inv_recibir"), {"product_id": self.molida.pk, "qty": "1"}
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.stock(self.molida), Decimal("3.000"))
