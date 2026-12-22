"""Tests of the `preview_seed` command and of the pages it feeds in the preview."""

import io
import uuid
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, models
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from config.urls_preview import PreviewGateway, install_preview_gateway
from inventory import packages
from inventory.models import (
    Category,
    CutSpec,
    LandingPick,
    Package,
    Product,
    Promotion,
    StoreCutSpec,
)
from panel.management.commands.preview_seed import PREVIEW_ADMIN_ID
from panel.models import Profile
from ventas import services
from ventas.models import DeliveryZone, PanelOrder, ProductSize

ORDER_STATUSES = {"pending", "confirmed", "preparing", "ready", "delivered", "cancelled"}

# Every page a person can open today with a GET, in the store and in the panel.
PAGES = [
    "/",
    "/productos/",
    "/acceso/",
    "/carrito/",
    "/panel/",
    "/panel/mas/",
    "/panel/clientes/",
    "/panel/compras/",
    "/panel/descuentos/",
    "/panel/ajustes/",
    "/panel/pedidos/",
    "/panel/productos/",
    "/panel/ventas/nueva/",
    "/panel/buildads/",
    "/panel/productads/",
]


def sign_in_preview_admin(client):
    """Enter as preview.sh says: an invite for the synthetic admin, then its POST."""
    out = io.StringIO()
    call_command(
        "issue_review_invite",
        "--supabase-user",
        str(PREVIEW_ADMIN_ID),
        "--label",
        "Local preview",
        "--days",
        "1",
        "--base-url",
        "http://127.0.0.1:8000",
        stdout=out,
    )
    link = next(line for line in out.getvalue().splitlines() if "/panel/invitado/" in line)
    response = client.post(urlsplit(link.strip()).path)
    if response.status_code != 302:
        raise AssertionError(f"The preview invite was refused ({response.status_code}).")


def seeded_counts():
    return {
        "categories": Category.objects.count(),
        "products": Product.objects.count(),
        "cut_specs": CutSpec.objects.count(),
        "promotions": Promotion.objects.count(),
        "sizes": ProductSize.objects.count(),
        "zones": DeliveryZone.objects.count(),
        "orders": PanelOrder.objects.count(),
        "profiles": Profile.objects.count(),
    }


class PreviewSeedGuardTests(TestCase):
    def test_command_refuses_to_run_without_the_preview_settings(self):
        with self.assertRaisesMessage(CommandError, "config.settings_preview"):
            call_command("preview_seed", verbosity=0)

        self.assertEqual(Product.objects.count(), 0)

    @override_settings(CARNI_PREVIEW=True)
    def test_command_refuses_a_database_that_is_not_sqlite(self):
        with (
            mock.patch.object(connection, "vendor", "postgresql"),
            self.assertRaisesMessage(CommandError, "SQLite"),
        ):
            call_command("preview_seed", verbosity=0)

        self.assertEqual(Product.objects.count(), 0)


class GatewaySwitchTests(SimpleTestCase):
    def setUp(self):
        saved = services._gateway  # noqa: SLF001
        self.addCleanup(setattr, services, "_gateway", saved)
        services._gateway = None  # noqa: SLF001

    def test_the_double_is_installed_with_the_preview_settings(self):
        with override_settings(SETTINGS_MODULE="config.settings_preview"):
            install_preview_gateway()

        self.assertIsInstance(services._gateway, PreviewGateway)  # noqa: SLF001

    def test_the_double_is_not_installed_with_other_settings(self):
        for module in ("config.settings", "config.settings_test"):
            with self.subTest(module=module), override_settings(SETTINGS_MODULE=module):
                install_preview_gateway()
                self.assertIsNone(services._gateway)  # noqa: SLF001


@override_settings(CARNI_PREVIEW=True)
class PreviewSeedDataTests(TestCase):
    def setUp(self):
        call_command("preview_seed", verbosity=0)

    def test_two_runs_leave_the_same_counts(self):
        first = seeded_counts()

        call_command("preview_seed", verbosity=0)

        self.assertEqual(seeded_counts(), first)

    def test_the_ledger_adds_up_for_every_product(self):
        # Rule 4: products.stock = sum(stock_movements); the preview opens each product with one
        # opening-balance movement, so the Inventario page shows 0 mismatches.
        from django.db.models import Sum

        from ventas.models import StockMovement

        sums = dict(
            StockMovement.objects.values("product_id")
            .annotate(total=Sum("delta"))
            .values_list("product_id", "total")
        )
        for product in Product.objects.all():
            with self.subTest(product=product.name):
                self.assertEqual(sums.get(product.pk, 0), product.stock)

    def test_there_is_one_example_order_flagged_second_batch(self):
        # Rule 2 seen in the panel: a paid order short of stock, marked as an example.
        flagged = PanelOrder.objects.filter(second_batch=True)

        self.assertEqual(flagged.count(), 1)
        order = flagged.get()
        self.assertTrue(order.customer_name.startswith("Ejemplo"))
        self.assertEqual(order.status, "confirmed")
        self.assertEqual(len(order.shortfalls), 1)
        self.assertEqual(order.shortfalls[0]["product_name"], order.lines[0]["product_name"])

    def test_the_opening_balance_is_written_like_seed_sql(self):
        # datos, 2026-11-28: the same row seed.sql and the migration write.
        from ventas.models import StockMovement

        rows = StockMovement.objects.all()
        self.assertTrue(rows.exists())
        for row in rows:
            with self.subTest(product=row.product_id):
                self.assertEqual(row.reason, "adjustment")
                self.assertEqual(row.note, "saldo inicial: stock que existía antes del libro")
                self.assertEqual(row.staff_ref, "seed")
                self.assertIsNone(row.order_id)
                self.assertIsNone(row.lot_id)
                self.assertIsNone(row.via_product_id)
                self.assertNotEqual(row.delta, 0)

    def test_a_second_run_writes_no_second_opening_balance(self):
        from ventas.models import StockMovement

        before = StockMovement.objects.count()

        call_command("preview_seed", verbosity=0)

        self.assertEqual(StockMovement.objects.count(), before)

    def test_products_are_sold_by_kilo_by_piece_and_by_package_as_seed_sql_says(self):
        units = set(Product.objects.values_list("price_unit", flat=True))

        self.assertEqual(units, {"kg", "piece", "package"})
        self.assertFalse(Product.objects.filter(category__slug="merch", price_unit="kg").exists())

    def test_there_is_an_order_in_every_status(self):
        statuses = set(PanelOrder.objects.values_list("status", flat=True))

        self.assertEqual(statuses, ORDER_STATUSES)

    def test_customer_names_and_phones_are_synthetic(self):
        phones = set(PanelOrder.objects.values_list("customer_phone", flat=True))

        self.assertTrue(phones)
        for phone in phones:
            self.assertTrue(phone.startswith("+52 444 000"), phone)

    def test_nothing_that_changes_how_a_product_looks_is_invented(self):
        self.assertEqual(Promotion.objects.count(), 0)
        self.assertEqual(ProductSize.objects.count(), 0)
        self.assertEqual(CutSpec.objects.count(), 0)
        self.assertEqual(StoreCutSpec.objects.count(), 0)

    def test_delivery_zones_exist(self):
        self.assertEqual(
            sorted(DeliveryZone.objects.values_list("fee", flat=True)),
            [Decimal("50.00"), Decimal("90.00"), Decimal("160.00"), Decimal("210.00")],
        )

    def test_the_synthetic_admin_has_an_admin_profile(self):
        self.assertTrue(Profile.is_admin(PREVIEW_ADMIN_ID))

    def test_a_database_with_a_category_seed_sql_does_not_know_is_refused(self):
        Category.objects.filter(pk=1).update(slug="otra")
        before = seeded_counts()

        with self.assertRaisesMessage(CommandError, "otra"):
            call_command("preview_seed", verbosity=0)

        self.assertEqual(seeded_counts(), before)
        self.assertEqual(Category.objects.get(pk=1).slug, "otra")

    def test_a_database_with_products_seed_sql_does_not_know_is_refused(self):
        Product.objects.create(
            category=Category.objects.first(), name="Arrachera marinada", price_per_kg=399
        )
        before = seeded_counts()

        with self.assertRaisesMessage(CommandError, "Delete the preview database file"):
            call_command("preview_seed", verbosity=0)

        self.assertEqual(seeded_counts(), before)


@override_settings(CARNI_PREVIEW=True)
class PreviewPackagesTests(TestCase):
    """The packages of the posters: only for the local preview, never for the exported site."""

    def test_the_command_writes_no_package_unless_asked(self):
        call_command("preview_seed", verbosity=0)

        self.assertEqual(Package.objects.count(), 0)
        self.assertEqual(LandingPick.objects.count(), 0)

    def test_the_six_packages_are_written_once_with_their_posters_prices(self):
        for _ in range(2):
            call_command("preview_seed", "--packages", verbosity=0)

        prices = dict(
            Product.objects.filter(package__isnull=False).values_list("name", "price_per_kg")
        )
        self.assertEqual(
            {name: int(price) for name, price in prices.items()},
            {
                "Paquete Mini": 930,
                "Paquete Uno": 1225,
                "Paquete Dos": 1835,
                "Paquete Tres": 2280,
                "Paquete Cuatro": 3475,
                "Paquete Cinco": 4845,
            },
        )
        uno = Product.objects.get(name="Paquete Uno")
        lines = packages.contents(uno)
        self.assertEqual(len(lines), 8)
        self.assertEqual(sum(line.is_extra for line in lines), 4)
        self.assertEqual(packages.parts_total(lines), 1245)
        self.assertTrue(uno.image_url)

    def test_one_order_carries_the_copy_of_its_packages_once(self):
        call_command("preview_seed", verbosity=0)
        before = PanelOrder.objects.count()

        for _ in range(2):
            call_command("preview_seed", "--packages", verbosity=0)

        self.assertEqual(PanelOrder.objects.count(), before + 1)
        [line] = PanelOrder.objects.get(customer_name="Ejemplo · Paquete").lines
        self.assertEqual((line["pieces"], line["subtotal"]), (2, "2450.00"))
        self.assertEqual(len(line["components"]), 8)
        self.assertEqual(line["components"][0]["amount"], "1.000")

    def test_the_landing_shows_some_of_them(self):
        call_command("preview_seed", "--packages", verbosity=0)

        self.assertEqual([p.name for p in packages.picks("carousel")], ["Paquete Cinco"])
        self.assertEqual(len(packages.picks("new")), 4)
        self.assertEqual(packages.picks("popular"), [])


@override_settings(
    ROOT_URLCONF="config.urls_preview", CARNI_PREVIEW=True, REVIEW_INVITES_ENABLED=True
)
class PreviewPagesTests(TestCase):
    def setUp(self):
        call_command("preview_seed", verbosity=0)
        self.gateway = PreviewGateway()
        patcher = mock.patch("ventas.services.get_gateway", return_value=self.gateway)
        patcher.start()
        self.addCleanup(patcher.stop)
        sign_in_preview_admin(self.client)

    def test_each_page_answers_200_with_the_synthetic_admin(self):
        for page in PAGES:
            with self.subTest(page=page):
                self.assertEqual(self.client.get(page).status_code, 200)

    def test_panel_home_shows_the_pending_orders_of_the_seed(self):
        pending = PanelOrder.objects.filter(status="pending").count()

        response = self.client.get("/panel/")

        self.assertEqual(response.context["metrics"]["pendientes"], pending)

    def test_purchases_page_lists_the_synthetic_lots(self):
        response = self.client.get("/panel/compras/")

        self.assertTrue(response.context["lots"])


@override_settings(CARNI_PREVIEW=True)
class PreviewGatewayTests(TestCase):
    def setUp(self):
        call_command("preview_seed", verbosity=0)

    def test_quote_prices_a_seeded_kilo_product(self):
        product = Product.objects.filter(price_unit="kg").first()

        quote = PreviewGateway().quote_cart(
            [{"product_id": product.pk, "mode": "weight", "amount": "1", "unit": "kg"}]
        )

        self.assertEqual(quote.lines[0].unit_price, product.price_per_kg)
        self.assertEqual(quote.lines[0].line_total_mxn, product.price_per_kg)

    def test_the_30_day_metrics_leave_out_older_orders(self):
        before = PreviewGateway().panel_kpis()["ticket_promedio_30d"]
        old = PanelOrder(
            order_id=uuid.uuid4(),
            status="delivered",
            channel="web",
            delivery_type="pickup",
            currency="MXN",
            total_mxn=Decimal("10000.00"),
            created_at=timezone.now() - timedelta(days=31),
            lines=[],
        )
        models.Model.save(old, force_insert=True)

        self.assertEqual(PreviewGateway().panel_kpis()["ticket_promedio_30d"], before)

    def test_no_lot_is_invented_seed_sql_has_no_lots_nor_piece_weights(self):
        self.assertTrue(Product.objects.exclude(price_unit="kg").exists())

        self.assertEqual(PreviewGateway().open_lots(), [])

    def test_exchange_rate_is_available(self):
        self.assertEqual(PreviewGateway().current_fx()["status"], "ok")


class PreviewScriptTests(SimpleTestCase):
    def test_the_script_issues_the_invite_for_the_seeded_admin(self):
        script = (Path(__file__).resolve().parents[1] / "scripts" / "preview.sh").read_text()

        self.assertIn(f'admin_id="{PREVIEW_ADMIN_ID}"', script)
        self.assertIn("issue_review_invite", script)
        self.assertNotIn("/preview/enter/", script)


class EnsureTablesGuardTests(TestCase):
    """GGA: the DDL for the unmanaged public mirrors only runs in the throwaway SQLite preview."""

    def test_it_refuses_outside_the_preview(self):
        from panel.management.commands import preview_seed

        with override_settings(CARNI_PREVIEW=False), self.assertRaises(CommandError):
            preview_seed.ensure_tables()

    def test_it_refuses_a_database_that_is_not_sqlite(self):
        from panel.management.commands import preview_seed

        with (
            override_settings(CARNI_PREVIEW=True),
            mock.patch.object(preview_seed.connection, "vendor", "postgresql"),
            self.assertRaises(CommandError),
        ):
            preview_seed.ensure_tables()
