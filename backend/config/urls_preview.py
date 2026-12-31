"""Routes of the local preview: the real ones, served on this machine only.

Only config.settings_preview points at this module. There is no entry of its own: the preview is
opened with a review invite (`issue_review_invite`, printed by scripts/preview.sh), whose GET only
shows a button and whose POST, with CSRF, opens the panel session. `LoopbackOnlyMiddleware` answers
404 to any request that does not come from this machine.

The Postgres functions of the store (quotes, metrics, lots, exchange rate) do not exist in SQLite.
With the preview settings `install_preview_gateway` puts `PreviewGateway` in their place: the double
the tests of `ventas` already use, fed from the preview database.
"""

from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import models, transaction
from django.http import Http404
from django.urls import path
from django.utils import timezone

from config import login_de_ejemplo
from config.urls import urlpatterns as real_urlpatterns
from cuentas.ejemplo import entrar
from inventory.models import Product, StoreCutSpec
from ventas import domain, services
from ventas.ejemplo import one_spaced, supplier_called
from ventas.models import (
    LoyaltyCustomer,
    LoyaltySettings,
    LoyaltyTier,
    PanelOrder,
    PurchaseLot,
    StockMovement,
    StoreSettings,
    Supplier,
)
from ventas.tests.support import FakeGateway

EXCHANGE_RATE = {"rate": Decimal("18.50"), "buffer_pct": Decimal("2"), "age_days": 0}


class PreviewGateway(FakeGateway):
    """`FakeGateway` with the products, orders and purchases of the preview database.

    What the admin saves in Inventario and in the affiliate plan stays in that database, so the
    next page shows it. Open lots are those of `FakeGateway`: none. seed.sql has no lots and no
    piece weights, and an invented weight per piece would show a product as something it is not.
    """

    def __init__(self):
        super().__init__(products={}, fx=dict(EXCHANGE_RATE))

    def register_purchase(
        self, product_id, qty, total_cost, note=None, staff_ref=None, supplier=None
    ):
        return self._receive(product_id, qty, total_cost, note, staff_ref, supplier)

    def register_lot(
        self,
        product_id,
        pieces,
        piece_weight_kg,
        total_cost,
        note=None,
        staff_ref=None,
        supplier=None,
    ):
        qty = pieces * piece_weight_kg
        return self._receive(product_id, qty, total_cost, note, staff_ref, supplier)

    @transaction.atomic
    def _receive(self, product_id, qty, total_cost, note, staff_ref, supplier):
        """Write the lot with its supplier, add it to the stock and to the ledger; return its id."""
        lot = PurchaseLot(supplier=supplier_called(supplier), total_cost=total_cost)
        models.Model.save(lot)
        self._move(product_id, qty, "purchase", note, staff_ref, lot.pk)
        return lot.pk

    def complete_checkout_attempt(self, *event):
        return self._numbered(super().complete_checkout_attempt(*event))

    def create_order_staff(self, **order):
        return self._numbered(super().create_order_staff(**order))

    @staticmethod
    def _numbered(result):
        """Give the new order the number of its day; in the store the database does it."""
        from panel.management.commands.preview_seed import number_orders

        number_orders()
        return result

    @transaction.atomic
    def rename_supplier(self, supplier_id, name):
        row = Supplier.objects.filter(pk=supplier_id).first()
        if row is None:
            raise services.GatewayError("supplier_not_found")
        same = supplier_called(name, write=False)
        if same is None or same.pk == row.pk:
            row.name = one_spaced(name)
            models.Model.save(row)
            return row.pk
        models.QuerySet(PurchaseLot).filter(supplier=row).update(supplier=same)
        models.Model.delete(row)
        return same.pk

    @transaction.atomic
    def adjust_stock(self, product_id, new_stock, reason, staff_ref=None):
        delta = new_stock - Product.objects.get(pk=product_id).stock
        if delta:
            self._move(product_id, delta, "count", reason, staff_ref)
        return new_stock

    @staticmethod
    def _move(product_id, delta, reason, note, staff_ref, lot_id=None):
        product = Product.objects.get(pk=product_id)
        product.stock += delta
        product.save(update_fields=["stock"])
        StockMovement.objects.create(
            product=product,
            delta=delta,
            reason=reason,
            note=note,
            staff_ref=staff_ref,
            lot_id=lot_id,
        )

    def set_store_minimums(self, pickup, delivery, staff_ref):
        row = StoreSettings.current()
        row.min_order_pickup, row.min_order_delivery = pickup, delivery
        row.save()

    def set_loyalty_settings(self, point_value_mxn, min_order_mxn, is_active, staff_ref):
        row = LoyaltySettings.objects.filter(pk=True).first() or LoyaltySettings(pk=True)
        row.point_value_mxn, row.min_order_mxn = point_value_mxn, min_order_mxn
        row.is_active, row.updated_by_staff = is_active, staff_ref
        models.Model.save(row)

    def save_loyalty_tier(self, tier_id, name, min_spend_mxn, earn_pct, staff_ref):
        last = LoyaltyTier.objects.aggregate(last=models.Max("pk"))["last"]
        row = LoyaltyTier(
            pk=tier_id or (last or 0) + 1,
            name=name,
            min_spend_mxn=min_spend_mxn,
            earn_pct=earn_pct,
            updated_by_staff=staff_ref,
        )
        models.Model.save(row)
        return row.pk

    def delete_loyalty_tier(self, tier_id, staff_ref):
        models.Model.delete(LoyaltyTier.objects.get(pk=tier_id))

    def adjust_loyalty_points(self, user_id, points, note, staff_ref):
        account = LoyaltyCustomer.objects.get(pk=user_id)
        account.points += points
        if account.points < 0:
            raise services.GatewayError("insufficient_points")
        models.Model.save(account)
        return account.points

    def recent_purchases(self, limit=20):
        return self._synthetic_purchases()[:limit]

    def quote_cart(self, items, currency="MXN"):
        self.products = self._catalog()
        return super().quote_cart(items, currency)

    @staticmethod
    def _catalog():
        weights = dict(StoreCutSpec.objects.values_list("product_id", "avg_piece_weight_kg"))
        return {
            product.pk: {
                "price_per_kg": product.price_per_kg,
                "price_unit": product.price_unit,
                "sale_modes": list(product.sale_modes),
                "avg_piece_weight_kg": weights.get(product.pk),
                "thickness_default_in": None,
            }
            for product in Product.objects.filter(is_active=True)
        }

    def _synthetic_purchases(self):
        """The lots of the ledger with what each one cost.

        One figure is invented, only for this preview: the 4 kg sold of every lot. The store reads
        it from its database.
        """
        costs, rows = dict(PurchaseLot.objects.values_list("pk", "total_cost")), []
        lots = StockMovement.objects.filter(reason="purchase", lot_id__isnull=False)
        for lot in lots.select_related("product").order_by("-created_at"):
            lot_id, product, qty = lot.lot_id, lot.product, lot.delta
            revenue = (product.price_per_kg * qty).quantize(Decimal("0.01"))
            cost = costs.get(lot_id, Decimal("0"))
            margin = revenue - cost
            rows.append({
                "lot_id": lot_id,
                "product_name": product.name,
                "created_at": lot.created_at,
                "qty": qty,
                "total_cost": cost,
                "unit_cost": (cost / qty).quantize(Decimal("0.0001")),
                "expected_revenue": revenue,
                "expected_margin": margin,
                "expected_margin_pct": (margin * 100 / revenue).quantize(Decimal("0.01")),
                "sold_qty": Decimal("4.000"),
                "sold_revenue": (product.price_per_kg * 4).quantize(Decimal("0.01")),
            })  # fmt: skip
        return rows

    def panel_kpis(self):
        """The metrics of the panel home from the preview orders of the last 30 days (shape D4)."""
        today = timezone.localdate()
        since = timezone.now() - timedelta(days=30)
        orders = list(
            PanelOrder.objects.filter(created_at__gte=since, status__in=domain.SALE_STATUSES)
        )
        today_orders = [o for o in orders if timezone.localtime(o.created_at).date() == today]
        by_day = {today - timedelta(days=n): Decimal("0") for n in range(6, -1, -1)}
        by_product = {}
        for order in orders:
            day = timezone.localtime(order.created_at).date()
            if day in by_day:
                by_day[day] += order.total_mxn
            for line in order.lines:
                entry = by_product.setdefault(line["product_name"], [Decimal("0"), Decimal("0")])
                entry[0] += Decimal(line["subtotal"])
                entry[1] += Decimal(line["quantity_kg"])
        total = sum((order.total_mxn for order in orders), Decimal("0"))
        by_income = sorted(by_product.items(), key=lambda item: item[1][0], reverse=True)

        def rows(products):
            return [
                {"producto": name, "ingreso": str(income), "kg": str(kilos)}
                for name, (income, kilos) in products
            ]

        return {
            "ventas_hoy": {
                "total": str(sum((o.total_mxn for o in today_orders), Decimal("0"))),
                "pedidos": len(today_orders),
            },
            "pendientes": sum(order.status in ("confirmed", "preparing") for order in orders),
            "ticket_promedio_30d": str((total / len(orders)).quantize(Decimal("0.01")))
            if orders
            else "0.00",
            "margen_30d": None,
            "top5": rows(by_income[:5]),
            "bottom5": rows(by_income[::-1][:5]),
            "serie_7d": [{"dia": day.isoformat(), "total": str(t)} for day, t in by_day.items()],
        }


LOOPBACK = {"127.0.0.1", "::1"}


class LoopbackOnlyMiddleware:
    """Answer 404 to every request that does not come from this machine.

    The real barrier of the preview, with runserver bound to 127.0.0.1: ALLOWED_HOSTS only checks
    the Host header, which the client chooses. In Docker this machine arrives from the gateway of
    the network of the container (`PREVIEW_GATEWAY`); its other containers are refused too.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        gateway = getattr(settings, "PREVIEW_GATEWAY", "")
        self.allowed = LOOPBACK | {gateway} if gateway else LOOPBACK

    def __call__(self, request):
        if request.META.get("REMOTE_ADDR") not in self.allowed:
            raise Http404
        return self.get_response(request)


def install_preview_gateway():
    """Put the double in place of the Postgres gateway, only under config.settings_preview."""
    if settings.SETTINGS_MODULE == "config.settings_preview":
        services._gateway = PreviewGateway()  # noqa: SLF001
        if not getattr(settings, "CARNI_STRIPE_TEST", False):
            from ventas.payments import preview as preview_payment

            preview_payment.install()


install_preview_gateway()

# The sample accounts (cuentas/ejemplo.py) enter with one click, with or without the sign-in
# service.
urlpatterns = [
    path("acceso/ejemplo/", entrar, name="acceso_de_ejemplo"),
    *real_urlpatterns,
]
if settings.CARNI_LOGIN_SERVICE:
    urlpatterns += [
        path("auth/v1/<path:resto>", login_de_ejemplo.auth_v1),
        path("_login/plantillas/<str:nombre>", login_de_ejemplo.plantilla),
        path("_login/sms/", login_de_ejemplo.sms),
    ]
