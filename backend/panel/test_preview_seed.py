"""Tests of the `preview_seed` command and of the pages it feeds in the preview."""

import io
import uuid
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

from django.apps import apps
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
from panel.management.commands.preview_seed import (
    PREVIEW_ADMIN_ID,
    SALES_DAYS,
    SALES_PER_WEEKDAY,
    SAMPLE_LOTS,
)
from panel.models import Profile
from ventas import services, temporalidades
from ventas.forms_mostrador import ANONYMOUS_NAME
from ventas.models import (
    DeliveryZone,
    LoyaltyCustomer,
    PanelOrder,
    ProductSize,
    PurchaseLot,
    ShopSettings,
    Supplier,
)
from ventas.views.grafica import sales_by_cut, sales_in

ORDER_STATUSES = {
    "pending",
    "confirmed",
    "preparing",
    "ready",
    "out_for_delivery",
    "delivered",
    "cancelled",
}

# Every page a person can open today with a GET, in the store and in the panel.
PAGES = [
    "/",
    "/productos/",
    "/acceso/",
    "/carrito/",
    "/panel/",
    "/panel/mas/",
    "/panel/clientes/",
    "/panel/asistente/",
    "/panel/trabajadores/",
    "/panel/ajustes/",
    "/panel/pedidos/",
    "/panel/inventario/",
    "/panel/ventas/nueva/",
    "/panel/buildads/",
    "/panel/productads/",
]


# Retired in round 3: they redirect (301) and their content lives in the board and in Inicio.
RETIRED_PAGES = ["/panel/compras/", "/panel/entregas/", "/panel/descuentos/", "/panel/lealtad/"]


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

    def test_the_orders_of_each_day_are_numbered_from_one_by_their_time(self):
        days = {}
        for order in PanelOrder.objects.order_by("created_at", "order_id"):
            days.setdefault(timezone.localdate(order.created_at), []).append(order.daily_number)

        self.assertTrue(days)
        for day, numbers in days.items():
            with self.subTest(day=day):
                self.assertEqual(numbers, list(range(1, len(numbers) + 1)))

    def test_an_order_that_arrives_later_takes_the_next_number_of_its_day(self):
        from panel.management.commands.preview_seed import number_orders

        first = PanelOrder.objects.order_by("created_at", "order_id").first()
        day = timezone.localdate(first.created_at)
        same_day = [
            order.daily_number
            for order in PanelOrder.objects.all()
            if timezone.localdate(order.created_at) == day
        ]
        first.pk, first.daily_number = uuid.uuid4(), None
        models.Model.save(first, force_insert=True)

        number_orders()

        self.assertEqual(PanelOrder.objects.get(pk=first.pk).daily_number, max(same_day) + 1)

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

    def test_second_lot_orders_are_real_looking_one_waits_and_one_is_covered_by_stock(self):
        # Rule 2 seen in the panel: paid orders short of stock. Eduardo, 2026-12-10: never
        # "cliente de ejemplo"; one the stock covers (on the kanban) and one it does not (waiting).
        from ventas import segundo_lote

        flagged = list(PanelOrder.objects.filter(second_batch=True))

        self.assertGreaterEqual(len(flagged), 2)
        for order in flagged:
            self.assertEqual(order.status, "confirmed")
            self.assertTrue(order.shortfalls)
            self.assertNotIn("ejemplo", order.customer_name.lower())
            self.assertNotIn("test", order.customer_name.lower())
            self.assertNotIn("ejemplo", (order.notes or "").lower())
        waiting = segundo_lote.monitor().waiting_ids
        self.assertTrue(waiting, "no seeded order waits for stock")
        self.assertTrue(
            {order.pk for order in flagged} - waiting, "no seeded second-lot order is covered"
        )

    def test_customers_have_didactic_names_never_test_or_example(self):
        names = set(PanelOrder.objects.values_list("customer_name", flat=True))

        self.assertTrue({"Lupita Hernández", "Don Toño Ramírez", "Mariana Cázares"} <= names)
        for name in names:
            self.assertFalse(name.endswith("Test"), name)
            self.assertNotIn("ejemplo", name.lower(), name)

    def test_collaborators_have_real_names_never_prueba(self):
        from ventas.models import OrderAssignment

        names = set(OrderAssignment.objects.values_list("staff_name", flat=True))

        self.assertTrue(names)
        for name in names:
            for word in ("prueba", "test", "ejemplo"):
                self.assertNotIn(word, name.lower(), name)

    def test_a_database_seeded_before_loses_the_test_wording_on_the_next_run(self):
        # The preview database lives on between runs: rows an older seed wrote with «Ejemplo»,
        # «Test» and «Prueba» are renamed, and the old example order goes away.
        from ventas.models import OrderAssignment

        legacy_id = uuid.uuid5(
            uuid.UUID("6f1c3c1e-9a3b-4b7a-9d0e-5c0a7e1f2b3c"), "ejemplo-segundo-lote"
        )
        old = PanelOrder.objects.first()
        row = PanelOrder(
            **{f.attname: getattr(old, f.attname) for f in PanelOrder._meta.concrete_fields}
        )
        row.order_id = legacy_id
        row.customer_name = "Ejemplo · Segundo lote"
        models.Model.save(row, force_insert=True)
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE panel_orders SET customer_name = 'Mateo Ortega Test' "
                "WHERE customer_name = 'Chuy Villanueva'"
            )
        OrderAssignment.objects.filter(staff_name="Ana Ruiz").update(staff_name="Ana Prueba")

        call_command("preview_seed", verbosity=0)

        self.assertFalse(PanelOrder.objects.filter(pk=legacy_id).exists())
        for name in PanelOrder.objects.values_list("customer_name", flat=True):
            for word in ("prueba", "test", "ejemplo"):
                self.assertNotIn(word, name.lower(), name)
        for name in OrderAssignment.objects.values_list("staff_name", flat=True):
            self.assertNotIn("prueba", name.lower(), name)

    def test_the_opening_balance_is_written_like_seed_sql(self):
        # datos, 2026-11-28: the same row seed.sql and the migration write.
        from ventas.models import StockMovement

        rows = StockMovement.objects.exclude(note="Compra de ejemplo")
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

    def test_the_counter_has_the_limits_the_real_table_is_born_with(self):
        rules = ShopSettings.objects.get()

        self.assertEqual((rules.order_max_mxn, rules.max_line_weight_kg), (20000, 30))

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
class PreviewSalesTests(TestCase):
    """The invented sales of the boards: only for the local preview, never for the exported site."""

    def sales_of(self, runs=1):
        """What `--sales` adds to the orders the command always writes."""
        call_command("preview_seed", verbosity=0)
        board = list(PanelOrder.objects.values_list("pk", flat=True))
        for _ in range(runs):
            call_command("preview_seed", "--sales", verbosity=0)
        return PanelOrder.objects.exclude(pk__in=board)

    def test_the_command_writes_no_sale_unless_asked(self):
        call_command("preview_seed", verbosity=0)

        self.assertFalse(PanelOrder.objects.filter(channel="mostrador").exists())

    def test_there_are_sales_every_past_day_and_a_second_run_repeats_none(self):
        sales = self.sales_of(runs=2)
        days = {
            timezone.localdate(created) for created in sales.values_list("created_at", flat=True)
        }
        today = timezone.localdate()
        past = {today - timedelta(days=ago) for ago in range(1, SALES_DAYS + 1)}
        # Of today, only what has already happened: that depends on the hour of the run.
        self.assertEqual(days - {today}, past)
        self.assertFalse(sales.filter(created_at__gt=timezone.now()).exists())
        midnight = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
        self.assertEqual(
            sales.filter(created_at__lt=midnight).count(),
            sum(SALES_PER_WEEKDAY[day.weekday()] for day in past),
        )

    def test_they_come_from_the_three_channels_and_their_phones_are_synthetic(self):
        sales = self.sales_of()
        self.assertEqual(
            set(sales.values_list("channel", flat=True)), {"mostrador", "web", "whatsapp"}
        )
        for phone in set(sales.values_list("customer_phone", flat=True)) - {None}:
            self.assertTrue(phone.startswith("+52 444 000"), phone)

    def test_a_phone_is_one_customer_with_a_name_and_the_counter_may_not_know_it(self):
        names = {}
        for phone, name in self.sales_of().values_list("customer_phone", "customer_name"):
            names.setdefault(phone, set()).add(name)

        self.assertEqual(names.pop(None), {ANONYMOUS_NAME})
        for phone, given in names.items():
            self.assertEqual(len(given), 1, phone)
            self.assertNotRegex(given.pop(), r"(?i)ejemplo|test|prueba")

    def test_an_older_example_gets_the_names_too(self):
        sales = self.sales_of()
        expected = dict(sales.values_list("pk", "customer_name"))
        for order in sales:
            order.customer_name = "Venta de ejemplo"
            models.Model.save(order, update_fields=["customer_name"])

        call_command("preview_seed", verbosity=0)

        self.assertEqual(dict(sales.values_list("pk", "customer_name")), expected)

    def test_every_chart_of_the_home_has_something_to_draw(self):
        call_command("preview_seed", "--sales", verbosity=0)

        board = sales_by_cut(timezone.localdate(), 30)

        for kind in ("nuevos", "regresan", "sin_telefono"):
            with self.subTest(kind=kind):
                self.assertGreater(board["clientes"][kind], 0)
        self.assertEqual(
            {row["tipo"] for row in board["entregas"]}, {"mostrador", "pickup", "delivery"}
        )
        self.assertGreater(len(board["horas"]), 20)
        self.assertGreater(board["reembolsos"]["cuantos"], 0)

    def test_the_board_can_compare_each_of_its_periods_with_the_one_before(self):
        call_command("preview_seed", "--sales", verbosity=0)

        for days in (7, 30, 56):
            with self.subTest(days=days):
                board = sales_by_cut(timezone.localdate(), days)

                self.assertIsNotNone(board["cambio"]["ingresos"])
                self.assertGreater(len(board["cortes"]), 5)

    def test_the_history_reaches_five_years_and_each_one_sold_more_than_the_last(self):
        call_command("preview_seed", "--sales", "--history", verbosity=0)

        years = sales_in(temporalidades.window("anio"))["serie"]
        # This year is not over, so it is not compared.
        orders = [year["pedidos"] for year in years][:-1]
        self.assertGreater(orders[0], 100)
        self.assertEqual(orders, sorted(orders))
        for frame in ("mes", "semestre"):
            with self.subTest(frame=frame):
                bars = sales_in(temporalidades.window(frame))["serie"]
                self.assertTrue(all(bar["pedidos"] for bar in bars))

    def test_the_home_of_the_preview_names_what_sells_the_least(self):
        call_command("preview_seed", "--sales", verbosity=0)

        kpis = PreviewGateway().panel_kpis()

        least = [Decimal(row["ingreso"]) for row in kpis["bottom5"]]
        self.assertEqual(least, sorted(least))
        self.assertLessEqual(least[-1], Decimal(kpis["top5"][-1]["ingreso"]))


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
        [line] = PanelOrder.objects.get(customer_name="Rocío Salazar").lines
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

    def test_somebody_has_points_to_move_in_clientes(self):
        html = self.client.get("/panel/clientes/").content.decode()

        self.assertIn("Lucía Herrera (1,240 puntos)</option>", html)
        self.assertIn('name="movimiento"', html)

    def test_the_retired_pages_answer_a_redirect(self):
        for page in RETIRED_PAGES:
            with self.subTest(page=page):
                self.assertEqual(self.client.get(page).status_code, 301)

    def test_the_double_counts_the_paid_orders_as_postgres_does(self):
        paid = PanelOrder.objects.filter(status__in=("confirmed", "preparing")).count()

        kpis = PreviewGateway().panel_kpis()

        self.assertGreater(paid, 0)
        self.assertEqual(kpis["pendientes"], paid)
        # Lucía and Mateo have not paid: what they asked for today is not a sale.
        today = timezone.localdate()
        unpaid = PanelOrder.objects.filter(status="pending")
        self.assertTrue(unpaid.exists())
        self.assertEqual(
            Decimal(kpis["ventas_hoy"]["total"]),
            sum(
                (
                    order.total_mxn
                    for order in PanelOrder.objects.exclude(status__in=("pending", "cancelled"))
                    if timezone.localtime(order.created_at).date() == today
                ),
                Decimal(0),
            ),
        )

    def test_the_history_shows_the_synthetic_lots(self):
        history = self.client.get("/panel/inventario/?seccion=historial&tipo=entradas")

        self.assertContains(history, "Compra de ejemplo", count=SAMPLE_LOTS)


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

    def test_every_seeded_purchase_says_what_it_cost_and_who_it_came_from(self):
        lots = PurchaseLot.objects.filter(supplier__isnull=False, total_cost__gt=0)

        self.assertEqual(lots.count(), SAMPLE_LOTS)
        self.assertEqual(Supplier.objects.count(), 3)
        call_command("preview_seed", verbosity=0)
        self.assertEqual(PurchaseLot.objects.count(), SAMPLE_LOTS)

    def test_a_purchase_writes_its_supplier_once_and_a_correction_joins_two(self):
        gateway, product = PreviewGateway(), Product.objects.filter(price_unit="kg").first()
        first = gateway.register_purchase(
            product.pk, Decimal("5"), Decimal("400"), supplier="Don Beto"
        )
        same = gateway.register_purchase(
            product.pk, Decimal("5"), Decimal("390"), supplier=" dón  beto "
        )
        wrong = gateway.register_purchase(
            product.pk, Decimal("1"), Decimal("80"), supplier="Don Veto"
        )
        none = gateway.register_purchase(product.pk, Decimal("1"), Decimal("75"))

        beto = PurchaseLot.objects.get(pk=first).supplier
        self.assertEqual(PurchaseLot.objects.get(pk=same).supplier, beto)
        self.assertIsNone(PurchaseLot.objects.get(pk=none).supplier)
        mistake = PurchaseLot.objects.get(pk=wrong).supplier
        self.assertEqual(gateway.rename_supplier(mistake.pk, "DON BETO"), beto.pk)
        self.assertEqual(PurchaseLot.objects.get(pk=wrong).supplier, beto)
        self.assertEqual(gateway.rename_supplier(beto.pk, "Carnes Don Beto"), beto.pk)
        self.assertEqual(Supplier.objects.get(pk=beto.pk).name, "Carnes Don Beto")
        self.assertEqual(Supplier.objects.count(), 4)

    def test_a_new_order_takes_the_next_number_of_its_day(self):
        gateway, product = PreviewGateway(), Product.objects.filter(price_unit="kg").first()
        who = {"customer_name": "Carla Villar", "customer_phone": "4440000102", "notes": ""}
        where = {"delivery_type": "pickup", "delivery_address": None, "currency": "MXN"}
        at_the_counter = [
            gateway.create_order_staff(
                items=[{"product_id": product.pk, "mode": "weight", "amount": "1", "unit": "kg"}],
                channel="mostrador",
                payment_method="efectivo",
                staff_ref="panel",
                **who,
                **where,
            )
            for _ in range(2)
        ]
        attempt = gateway.open_checkout_attempt(
            provider="stripe",
            lines=[
                {
                    "product_id": product.pk,
                    "sale_mode": "weight",
                    "quantity_kg": "1.000",
                    "pieces": None,
                    "unit_price": "100.00",
                    "line_total_mxn": "100.00",
                    "discount_mxn": "0.00",
                }
            ],
            shipping_mxn="0",
            fx_rate=None,
            user_id=None,
            channel="web",
            **who,
            **where,
        )
        name = attempt["attempt_id"]
        gateway.attach_checkout_attempt_session(name, "cs_1", timezone.now() + timedelta(hours=1))
        by_card = gateway.complete_checkout_attempt(
            "evt_1", "cs_1", name, attempt["amount_minor"], attempt["currency"], "pi_1"
        )

        first, second, third = (
            PanelOrder.objects.get(pk=pk).daily_number
            for pk in [*at_the_counter, by_card["order_id"]]
        )
        self.assertEqual((second, third), (first + 1, first + 2))

    def test_no_lot_is_invented_seed_sql_has_no_lots_nor_piece_weights(self):
        self.assertTrue(Product.objects.exclude(price_unit="kg").exists())

        self.assertEqual(PreviewGateway().open_lots(), [])

    def test_points_are_redeemed_up_to_the_balance_as_postgres_does(self):
        lucia = LoyaltyCustomer.objects.get(full_name="Lucía Herrera")

        PreviewGateway().adjust_loyalty_points(lucia.user_id, -1240, "Canje", "panel")
        self.assertEqual(LoyaltyCustomer.objects.get(pk=lucia.pk).points, 0)
        with self.assertRaises(services.GatewayError) as refused:
            PreviewGateway().adjust_loyalty_points(lucia.user_id, -1, "Canje", "panel")

        self.assertEqual(refused.exception.code, "insufficient_points")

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


class MissingColumnsTests(TestCase):
    """The example store keeps its data between versions, so its mirrors gain the new columns."""

    def test_an_older_database_gains_the_columns_its_mirrors_have_now(self):
        from panel.management.commands import preview_seed

        real = connection.introspection.get_table_description

        def older(cursor, table):
            columns = real(cursor, table)
            return [c for c in columns if (table, c.name) != ("panel_orders", "daily_number")]

        editor = mock.MagicMock()
        with (
            mock.patch.object(PanelOrder._meta, "managed", False),  # the test runner turns it on
            mock.patch.object(connection.introspection, "get_table_description", older),
            mock.patch.object(connection, "schema_editor", return_value=editor),
        ):
            preview_seed.add_missing_columns(apps.get_models())

        added = editor.__enter__.return_value.add_field.call_args_list
        self.assertEqual(
            [(call.args[0], call.args[1].name) for call in added], [(PanelOrder, "daily_number")]
        )
