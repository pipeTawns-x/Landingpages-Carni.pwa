"""Tests for the Inicio of the panel (/panel/, panel:inicio), slice 1 of T7d.

The page (ventas/inicio.html) shows what was sold today, the open orders and what needs a person,
the board of the sales, and what panel.metrics reads: the stock, which of what people buy is
running out and the margin of each product (cost against price). Shrinkage and the stock per
source arrive with T7b: nothing about them is drawn yet.
"""

import datetime
import re
import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.test import Client
from django.urls import resolve, reverse
from django.utils import timezone

from inventory.models import Product, ProductCost
from ventas.models import PanelOrder
from ventas.tests.support import SalesTestCase, inline_code
from ventas.tests.test_activity import sale
from ventas.tests.test_comanda import luminance


def make_order(total, days_ago=0, status="delivered"):
    created = timezone.now() - datetime.timedelta(days=days_ago)
    row = PanelOrder(
        order_id=uuid.uuid4(),
        status=status,
        channel="mostrador",
        customer_name="Cliente",
        delivery_type="pickup",
        delivery_address={},
        currency="MXN",
        total_mxn=Decimal(total),
        created_at=created,
        updated_at=created,
        lines=[],
    )
    # The mirror is read-only for Django: write it the way the database would.
    models.Model.save(row, force_insert=True)
    return row


class InicioTests(SalesTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("panel:inicio")
        self.category = self.store["bistec"].category

    def get(self):
        return self.client.get(self.url)

    def html(self):
        return self.get().content.decode()

    def test_the_home_of_ventas_draws_it_in_place(self):
        response = self.get()

        self.assertEqual(response.status_code, 200)
        # One page, improved in place: ventas/inicio.html, no parallel template on top of it.
        self.assertTemplateUsed(response, "ventas/inicio.html")
        self.assertTemplateNotUsed(response, "panel/inicio.html")
        self.assertContains(response, "Últimos pedidos")
        self.assertContains(
            response, "<title>Inicio · Panel · Carnicería El Señor de La Misericordia</title>"
        )

    def test_the_panel_route_is_served_by_the_guarded_home_of_ventas(self):
        view = resolve(self.url).func

        self.assertEqual((view.__module__, view.__name__), ("panel.views", "inicio"))

    def test_a_post_is_answered_as_before_not_with_405(self):
        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 200)

    def assert_contrast(self, over, under, least):
        """WCAG 1.4.3 and 1.4.11, with the colors the compiled stylesheet really has."""
        css = (settings.BASE_DIR / "static" / "panel" / "panel.css").read_text(encoding="utf-8")

        def shine(name):
            value = re.search(rf"--color-{name}:#([0-9a-f]+)\b", css).group(1)
            return luminance(value if len(value) == 6 else "".join(digit * 2 for digit in value))

        darker, lighter = sorted((shine(over), shine(under)))
        self.assertGreaterEqual((lighter + 0.05) / (darker + 0.05), least)

    def test_the_colors_of_the_board_keep_3_to_1_and_a_rise_reads_as_text(self):
        for color in ("chart-quiet", "red", "sand", "chart-blue", "chart-copper"):
            with self.subTest(color=color):
                self.assert_contrast(color, "surface-2", 3)
        self.assert_contrast("up", "surface-2", 4.5)
        # What is written on each tile of the mosaic.
        for ink, tile in (
            ("bg", "sand"),
            ("bg", "chart-copper"),
            ("white", "red"),
            ("white", "chart-blue"),
            ("white", "chart-rest"),
        ):
            with self.subTest(ink=ink, tile=tile):
                self.assert_contrast(ink, tile, 4.5)

    def test_the_margin_of_each_product_thinnest_first_with_the_loss_marked(self):
        for name, price, cost in (("Arrachera", "400.00", "200.00"), ("Molida", "180", "200")):
            product = Product.objects.create(
                category=self.category, name=name, price_per_kg=Decimal(price)
            )
            ProductCost.objects.create(product=product, cost_per_kg=Decimal(cost))

        html = self.html()

        section = re.search(r'aria-labelledby="margen-titulo".*?</section>', html, re.DOTALL)
        text = section.group(0)
        self.assertLess(text.index("Molida"), text.index("Arrachera"))
        self.assertIn("-$20.00", text)
        self.assertIn("50.0 %", text)
        self.assertIn("Pierde", text)

    def test_without_costs_the_margin_points_to_compras(self):
        html = self.html()

        self.assertNotIn('id="margen-titulo"', html)
        note = re.search(r"<p[^>]*>Registra lo que te cuesta.*?</p>", html, re.DOTALL).group(0)
        self.assertIn(reverse("panel:compras"), note)

    def test_it_says_how_much_is_little(self):
        section = re.search(r'aria-labelledby="stock-titulo".*?</section>', self.html(), re.DOTALL)

        self.assertIn("Con poco (5 o menos)", section.group(0))

    def test_what_sells_and_is_running_out_is_listed_and_links_to_each_product(self):
        Product.objects.update(stock=Decimal("50"))
        product = Product.objects.create(
            category=self.category, name="Costilla", price_per_kg=Decimal("100"), stock=Decimal("2")
        )
        sale(product, timezone.now())

        html = self.html()

        section = re.search(r'aria-labelledby="stock-titulo".*?</section>', html, re.DOTALL)
        self.assertIn("Costilla", section.group(0))
        self.assertIn("2 kg", section.group(0))
        self.assertIn(reverse("inventory:detail", args=[product.pk]), section.group(0))

    def test_with_enough_stock_it_says_so(self):
        Product.objects.update(stock=Decimal("50"))

        self.assertContains(self.get(), "lo que la gente compra tiene existencias suficientes")

    def test_shrinkage_and_stock_per_source_are_not_drawn_before_t7b(self):
        html = self.html()

        self.assertNotIn("Merma", html)
        self.assertNotIn("merma", html)
        self.assertNotIn("por fuente", html)

    def test_it_works_without_javascript_or_inline_styles(self):
        make_order("120.00")  # with a sale the chart and its fallback are drawn

        html = self.html()

        self.assertEqual(inline_code(html), [])
        self.assertIn("data-grafica-respaldo", html)

    def test_names_from_the_database_are_drawn_as_text(self):
        product = Product.objects.create(
            category=self.category,
            name="<b>x</b>",
            price_per_kg=Decimal("100"),
            stock=Decimal("1"),
        )
        ProductCost.objects.create(product=product, cost_per_kg=Decimal("50"))

        html = self.html()

        self.assertNotIn("<b>x</b>", html)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", html)

    def test_an_anonymous_visitor_is_sent_to_the_access_bridge(self):
        response = Client().get(self.url)

        self.assertRedirects(response, reverse("panel:acceso"), fetch_redirect_response=False)
