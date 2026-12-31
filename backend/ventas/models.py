"""Mirrors of the Supabase objects that the sales pages read.

`panel_orders` is a view of the store (SECURITY DEFINER, `SELECT` only for the `django` role)
that joins an order with its lines and with the name to show for the customer. Django reads it
and never writes it: an order is born and changes through the Postgres functions (see
`ventas.services`), so a write from Django is refused here the way `inventory.ReadOnlyModel`
refuses it for every mirror.

`ProductSize` and `DeliveryZone` are the two tables of the standard prices (S13, T7a): the sizes
a product is sold in, and the delivery fee by distance. The owner edits the sizes from the panel
(`inventory/views_sizes.py`); the screen for the delivery zones does not exist yet. The migration
supabase/migrations/20261124000001 gives the `django` role the right to write both tables, and
20261129000001 adds the `label` and `fixed_price` of a size. Like every table of `public` they are
unmanaged: Django never emits DDL for them, except the throwaway SQLite preview (see
`preview_seed.ensure_tables`, which refuses any other database) and the test runner's in-memory
SQLite. The CHECKs below only exist so that those SQLite tables refuse what Postgres refuses.
"""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import (
    Avg,
    CheckConstraint,
    Count,
    DurationField,
    ExpressionWrapper,
    F,
    Q,
    Sum,
    UniqueConstraint,
)
from django.db.models.functions import Length, Trim
from django.db.models.lookups import GreaterThanOrEqual, LessThanOrEqual
from django.utils import timezone

from inventory.models import Product, ReadOnlyModel
from inventory.pricing import (
    DEFAULT_ROUNDING_STEP,
    MAX_SIZE_GRAMS,
    ROUNDING_STEPS,
    sells_pieces_by_kg,
)
from ventas import domain


class PanelOrder(ReadOnlyModel):
    """One order as the panel shows it, with its lines already aggregated in `lines`.

    `lines` is a list of `{product_id, product_name, sale_mode, quantity_kg, pieces,
    unit_price, discount, subtotal, note}` with the money and the kilos as text.
    """

    order_id = models.UUIDField(primary_key=True)
    status = models.TextField()
    channel = models.TextField()
    # The name to show: the one typed at the counter, or the full name of the web customer.
    customer_name = models.TextField(null=True, blank=True)  # noqa: DJ001
    customer_phone = models.TextField(null=True, blank=True)  # noqa: DJ001
    delivery_type = models.TextField()
    delivery_address = models.JSONField(default=dict, blank=True, null=True)
    notes = models.TextField(null=True, blank=True)  # noqa: DJ001
    payment_method = models.TextField(null=True, blank=True)  # noqa: DJ001
    currency = models.TextField()
    total_mxn = models.DecimalField(max_digits=10, decimal_places=2)
    total_usd = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    fx_rate_used = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    staff_ref = models.TextField(null=True, blank=True)  # noqa: DJ001
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField(null=True, blank=True)
    lines = models.JSONField(default=list)
    # Rule 2: a paid order whose stock fell short is never refused; it waits for the next batch.
    second_batch = models.BooleanField(default=False)
    # What the stock still owes, one row per product: [{product_id, product_name, short_qty}].
    shortfalls = models.JSONField(default=list)
    # 20261128000009: the first moment the order reached "ready" (a trigger fills it).
    ready_at = models.DateTimeField(null=True, blank=True)
    # 20261229000003: 1, 2, 3… and again from 1 the next day. Empty in the orders from before.
    daily_number = models.PositiveIntegerField(null=True, blank=True, verbose_name="folio del día")

    class Meta:
        managed = False
        db_table = "panel_orders"
        ordering = ["-created_at"]
        verbose_name = "pedido"
        verbose_name_plural = "pedidos"

    def __str__(self) -> str:
        return f"order {self.pk} ({self.status})"

    @property
    def short_id(self) -> str:
        """The first eight characters of the id: the code that is never repeated."""
        return str(self.pk)[:8]

    @property
    def folio(self) -> str:
        """What people say out loud: the number of the day, or the code of an older order."""
        return str(self.daily_number or self.short_id)

    @property
    def customer_note(self) -> str:
        """Only what the customer wrote, without the mark of the store (`domain.STORE_NOTE`)."""
        return (self.notes or "").removeprefix(domain.STORE_NOTE).strip()


ROUNDING_STEP_LABELS = {
    Decimal("0.01"): "Al centavo",
    Decimal("0.10"): "A 10 centavos",
    Decimal("0.50"): "A 50 centavos",
    Decimal("1.00"): "Al peso",
}


class OrderAccount(ReadOnlyModel):
    """Which account an order belongs to (`panel_order_accounts`, a view for django only). Orders
    without an account, a guest or a counter sale, are not in it."""

    order_id = models.UUIDField(primary_key=True)
    account_id = models.UUIDField()

    class Meta:
        managed = False
        db_table = "panel_order_accounts"


class AccountPhone(ReadOnlyModel):
    """The phone of an account with all but its last two digits hidden (`panel_account_phones`, a
    view for django only). The database does the hiding, so the number never reaches Django."""

    account_id = models.UUIDField(primary_key=True)
    phone_masked = models.TextField(null=True, blank=True)  # noqa: DJ001

    class Meta:
        managed = False
        db_table = "panel_account_phones"


class ProductSize(models.Model):
    """A standard weight a product is sold in: "340 g costs $265" (Eduardo, 2026-11-23).

    The weight is stored, and optionally a `fixed_price` typed by the owner. Without one the price
    is `weight x price per kilo`, rounded half up to `rounding_step`, so changing the price per
    kilo reprices the size and it cannot go stale (see `inventory.pricing.size_price`); with one,
    the price is exactly that (see `inventory.pricing.size_unit_price`). A product has one size
    per weight.
    """

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="sizes",
        db_column="product_id",
        verbose_name="producto",
    )
    grams = models.IntegerField(verbose_name="gramaje (g)")
    rounding_step = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        default=DEFAULT_ROUNDING_STEP,
        choices=list(ROUNDING_STEP_LABELS.items()),
        verbose_name="redondeo del precio",
        help_text="Al peso: 340 g a $779/kg cuestan $265 y no $264.86.",
    )
    # 20261129000001: what the owner calls the size, and the price she typed for it. NULL in
    # `fixed_price` keeps the derived price (weight x price per kilo, rounded at `rounding_step`).
    label = models.CharField(  # noqa: DJ001 (a nullable text column of Supabase)
        max_length=40, null=True, blank=True, verbose_name="nombre"
    )
    fixed_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="precio fijo",
        help_text="Lo que cuesta una pieza de este gramaje, sin importar el precio por kilo.",
    )
    is_active = models.BooleanField(default=True, verbose_name="activo")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="creado el")

    class Meta:
        managed = False
        db_table = "product_sizes"
        ordering = ["product_id", "grams"]
        verbose_name = "tamaño estándar"
        verbose_name_plural = "tamaños estándar"
        constraints = [
            UniqueConstraint(fields=["product", "grams"], name="product_sizes_product_grams_key"),
            CheckConstraint(
                condition=Q(grams__gte=1, grams__lte=MAX_SIZE_GRAMS),
                name="product_sizes_grams_range",
            ),
            CheckConstraint(
                condition=Q(rounding_step__in=list(ROUNDING_STEPS)),
                name="product_sizes_rounding_step_allowed",
            ),
            CheckConstraint(
                condition=Q(label__isnull=True)
                | Q(
                    GreaterThanOrEqual(Length(Trim("label")), 1),
                    LessThanOrEqual(Length(Trim("label")), 40),
                ),
                name="product_sizes_label_length",
            ),
            CheckConstraint(
                condition=Q(fixed_price__isnull=True) | Q(fixed_price__gt=0),
                name="product_sizes_fixed_price_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.grams} g · producto {self.product_id}"

    def clean(self) -> None:
        super().clean()
        if self.product_id is None:
            return
        if self.product.price_unit != Product.PriceUnit.KG:
            raise ValidationError(
                {"product": "Solo los productos con precio por kilo tienen tamaños estándar."}
            )
        if not sells_pieces_by_kg(self.product):
            raise ValidationError(
                {"product": "Activa la venta por pieza de este producto antes de darle tamaños."}
            )


class DeliveryZone(models.Model):
    """A ring of distance around the shop with its delivery fee (Carnívoros: $50 up to 5.5 km).

    The zone covers `from_km < distance <= to_km`; the first one, from 0, also covers a distance
    of exactly 0. The upper edge being inclusive is an assumption (nobody published it). Beyond
    the last active zone there is no delivery to the door. The fee does not depend on the order.
    """

    name = models.CharField(max_length=60, verbose_name="nombre")
    from_km = models.DecimalField(max_digits=5, decimal_places=2, verbose_name="desde (km)")
    to_km = models.DecimalField(max_digits=5, decimal_places=2, verbose_name="hasta (km)")
    fee = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="costo de envío")
    is_active = models.BooleanField(default=True, verbose_name="activa")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="creada el")

    class Meta:
        managed = False
        db_table = "delivery_zones"
        ordering = ["from_km", "id"]
        verbose_name = "zona de envío"
        verbose_name_plural = "zonas de envío"
        constraints = [
            CheckConstraint(condition=Q(from_km__gte=0), name="delivery_zones_from_km_not_neg"),
            CheckConstraint(condition=Q(to_km__gt=F("from_km")), name="delivery_zones_range"),
            CheckConstraint(condition=Q(fee__gte=0), name="delivery_zones_fee_not_negative"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.from_km}-{self.to_km} km): ${self.fee}"

    def clean(self) -> None:
        """Postgres refuses two active zones that overlap (an exclusion constraint); say why."""
        super().clean()
        if not self.is_active or self.from_km is None or self.to_km is None:
            return
        bounds = (self.from_km, self.to_km)
        if any(isinstance(km, Decimal) and not km.is_finite() for km in bounds):
            return  # `clean_fields` already reported it; do not query with a NaN or an Infinity
        overlapping = (
            DeliveryZone.objects.filter(
                is_active=True, from_km__lt=self.to_km, to_km__gt=self.from_km
            )
            .exclude(pk=self.pk)
            .first()
        )
        if overlapping is not None:
            raise ValidationError(
                f"Esta zona se traslapa con «{overlapping.name}» "
                f"({overlapping.from_km}-{overlapping.to_km} km)."
            )


class ShopSettings(models.Model):
    """The one row of the store's checkout rules (`public.shop_settings`, T9 contract §5).

    Owned by Supabase like every table of `public`; the panel edits it (T7d). A missing row means
    "no rule": no free shipping, no store minimum or maximum, no weight cap per line.
    `checkout_minutes` is how long a payment session keeps the stock reserved (30 to 1440).
    """

    id = models.BooleanField(primary_key=True, default=True)
    free_shipping_from_mxn = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    order_min_mxn = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    order_max_mxn = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    max_line_weight_kg = models.DecimalField(max_digits=8, decimal_places=3, null=True, blank=True)
    checkout_minutes = models.PositiveIntegerField(default=30)
    delivery_window_hours = models.PositiveIntegerField(default=4)
    updated_at = models.DateTimeField(default=timezone.now)
    updated_by = models.CharField(max_length=100, null=True, blank=True)  # noqa: DJ001

    class Meta:
        managed = False
        db_table = "shop_settings"
        constraints = [
            CheckConstraint(
                condition=Q(checkout_minutes__gte=30) & Q(checkout_minutes__lte=1440),
                name="shop_settings_checkout_minutes_range",
            ),
        ]

    def __str__(self) -> str:
        return "shop settings"

    @classmethod
    def current(cls) -> "ShopSettings":
        """The row in force, or an unsaved one with no rules when the table is empty."""
        return cls.objects.filter(pk=True).first() or cls()


class OrderPayment(ReadOnlyModel):
    """The card charge of one order (`public.order_payments`, T9 contract §5).

    It is the state of the charge, not of the order: the order keeps its own machine
    (`set_order_status`). Money in minor units (`amount_minor`, centavos or cents), never a float.
    Read-only here: the `django` role has SELECT only, and writes go through the SECURITY DEFINER
    doors of datos (`complete_checkout_attempt` creates it already paid, with its order).
    """

    class Status(models.TextChoices):
        OPEN = "open"
        PAID = "paid"
        EXPIRED = "expired"
        MISMATCH = "mismatch"
        REFUND_PENDING = "refund_pending"
        REFUNDED = "refunded"

    order_id = models.UUIDField(unique=True)
    provider = models.TextField(default="stripe")
    session_id = models.TextField(unique=True, null=True, blank=True)  # noqa: DJ001
    payment_intent_id = models.TextField(null=True, blank=True)  # noqa: DJ001
    amount_minor = models.BigIntegerField()
    currency = models.TextField()  # "mxn" or "usd", as Stripe writes it
    expires_at = models.DateTimeField(null=True, blank=True)
    status = models.TextField(choices=Status.choices, default=Status.OPEN)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "order_payments"
        constraints = [
            CheckConstraint(condition=Q(amount_minor__gt=0), name="order_payments_amount_pos"),
            CheckConstraint(
                condition=Q(currency__in=["mxn", "usd"]), name="order_payments_currency"
            ),
        ]

    def __str__(self) -> str:
        return f"payment of {self.order_id} ({self.status})"


class PaymentEvent(ReadOnlyModel):
    """One webhook event already processed (`public.payment_events`): the idempotency key."""

    event_id = models.TextField(primary_key=True)
    type = models.TextField()
    order_id = models.UUIDField(null=True, blank=True)
    received_at = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "payment_events"

    def __str__(self) -> str:
        return self.event_id


class PaymentAlert(ReadOnlyModel):
    """An open "cobro sin pedido" (`panel_payment_alerts`, datos' view of 20261128000001).

    A paid Stripe session that did not match its checkout attempt: the customer was charged and
    no order was born. The panel lists them (F1) so the money is refunded by
    `payment_intent_id`; `resolve_checkout_mismatch(mismatch_id, ...)` closes one, and the view
    stops listing it. `amount_minor` and `currency` are what was really charged.
    """

    REASONS = {
        "attempt": "La sesión no corresponde a su intento de cobro",
        "amount": "El monto cobrado no coincide",
        "currency": "La moneda cobrada no coincide",
        "product_missing": "Un producto del pedido ya no existe",
    }

    mismatch_id = models.BigIntegerField(primary_key=True)
    attempt_id = models.UUIDField()
    session_id = models.TextField()
    payment_intent_id = models.TextField(null=True, blank=True)  # noqa: DJ001
    amount_minor = models.BigIntegerField(null=True, blank=True)
    currency = models.TextField(null=True, blank=True)  # noqa: DJ001
    customer_name = models.TextField(null=True, blank=True)  # noqa: DJ001
    customer_phone = models.TextField(null=True, blank=True)  # noqa: DJ001
    kind = models.TextField(default="mismatch")
    reason = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "panel_payment_alerts"
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"payment alert {self.reason} of {self.session_id}"

    @property
    def reason_label(self) -> str:
        return self.REASONS.get(self.reason, self.reason)

    @property
    def amount(self) -> Decimal | None:
        """What was charged, in pesos or dollars (minor units / 100), for the panel to show."""
        if self.amount_minor is None:
            return None
        return (Decimal(self.amount_minor) / 100).quantize(Decimal("0.01"))


class OrderRefund(ReadOnlyModel):
    """One refund of a card charge (`order_refunds`, 20261128000005); Django only reads it.

    `requested` until Stripe answers for good (`record_refund_result`: succeeded or failed); a
    Stripe `pending` refund stays `requested` and still counts against the charge.
    """

    id = models.BigIntegerField(primary_key=True)
    order_id = models.UUIDField()
    payment_id = models.BigIntegerField()
    amount_minor = models.BigIntegerField()
    currency = models.TextField()
    reason = models.TextField()
    requested_by = models.TextField()
    status = models.TextField(default="requested")
    provider_refund_id = models.TextField(null=True, blank=True)  # noqa: DJ001
    failure_code = models.TextField(null=True, blank=True)  # noqa: DJ001
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "order_refunds"

    def __str__(self) -> str:
        return f"refund {self.id} of {self.order_id} ({self.status})"

    @classmethod
    def unsettled(cls):
        """The refunds whose money is not with the customer: still under way, or failed and not
        asked again for the same amount or more."""
        asked_again = cls.objects.filter(
            payment_id=models.OuterRef("payment_id"),
            id__gt=models.OuterRef("id"),
            amount_minor__gte=models.OuterRef("amount_minor"),
            status__in=("requested", "succeeded"),
        )
        return cls.objects.filter(status__in=("requested", "failed")).exclude(
            models.Exists(asked_again), status="failed"
        )


class LoyaltySettings(ReadOnlyModel):
    """The loyalty program (`loyalty_settings`, one row, 20261128000010). Written only through
    `set_loyalty_settings`; Django reads it."""

    id = models.BooleanField(primary_key=True, default=True)
    point_value_mxn = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("1.00"))
    min_order_mxn = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    is_active = models.BooleanField(default=False)
    updated_at = models.DateTimeField(default=timezone.now)
    updated_by_staff = models.TextField(null=True, blank=True)  # noqa: DJ001

    class Meta:
        managed = False
        db_table = "loyalty_settings"

    def __str__(self) -> str:
        return "loyalty settings"


class LoyaltyTier(ReadOnlyModel):
    """A level of the program (`loyalty_tiers`): from `min_spend_mxn` delivered, `earn_pct`."""

    id = models.IntegerField(primary_key=True)
    name = models.TextField()
    min_spend_mxn = models.DecimalField(max_digits=12, decimal_places=2)
    earn_pct = models.DecimalField(max_digits=5, decimal_places=2)
    updated_at = models.DateTimeField(default=timezone.now)
    updated_by_staff = models.TextField(null=True, blank=True)  # noqa: DJ001

    class Meta:
        managed = False
        db_table = "loyalty_tiers"
        ordering = ["min_spend_mxn"]

    def __str__(self) -> str:
        return self.name


class LoyaltyCustomer(ReadOnlyModel):
    """A customer of the program (`panel_loyalty_customers`, a view for django only): balance,
    lifetime delivered spend and current tier."""

    user_id = models.UUIDField(primary_key=True)
    full_name = models.TextField(null=True, blank=True)  # noqa: DJ001
    points = models.IntegerField(default=0)
    lifetime_spend_mxn = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    tier_name = models.TextField(null=True, blank=True)  # noqa: DJ001
    earn_pct = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    class Meta:
        managed = False
        db_table = "panel_loyalty_customers"

    def __str__(self) -> str:
        return f"{self.full_name or self.user_id}: {self.points} points"


class LoyaltyMovement(ReadOnlyModel):
    """One row of the points ledger (`loyalty_movements`): earn, adjust (a redemption is a
    negative adjust) or opening. profiles.points is always their sum."""

    id = models.BigIntegerField(primary_key=True)
    user_id = models.UUIDField()
    points = models.IntegerField()
    reason = models.TextField()
    order_id = models.UUIDField(null=True, blank=True)
    note = models.TextField(null=True, blank=True)  # noqa: DJ001
    staff_ref = models.TextField(null=True, blank=True)  # noqa: DJ001
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "loyalty_movements"

    def __str__(self) -> str:
        return f"{self.points} points ({self.reason})"


class DeliveryCode(ReadOnlyModel):
    """The delivery code of a paid order (`order_delivery_codes`, 20261126000002 §6).

    Never the code itself: its HMAC and the nonce it is derived from (`ventas.delivery`). Written
    only by `issue_delivery_code` and `redeem_delivery_code`; Django reads it.
    """

    order_id = models.UUIDField(primary_key=True)
    code_hmac = models.BinaryField()
    nonce = models.BinaryField()
    issued_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    attempts = models.SmallIntegerField(default=0)
    locked_at = models.DateTimeField(null=True, blank=True)
    used_at = models.DateTimeField(null=True, blank=True)
    used_by = models.TextField(null=True, blank=True)  # noqa: DJ001
    used_channel = models.TextField(null=True, blank=True)  # noqa: DJ001

    class Meta:
        managed = False
        db_table = "order_delivery_codes"

    def __str__(self) -> str:
        return f"delivery code of {self.order_id}"


class StockMovement(models.Model):
    """One row of the stock ledger (`public.stock_movements`), the history of `products.stock`.

    In production the `django` role only reads it: the SECURITY DEFINER functions write it
    (`change_product_stock`, `transfer_product_stock`, 20261126000001). The SQLite door of
    `inventory.stock` (tests and local preview) writes it through the ORM, inside the same
    transaction that changes the stock. `via_product_id` is the other product of a transfer.
    It is an unmanaged mirror: Django reads it and never changes its structure.
    """

    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="+", db_column="product_id"
    )
    delta = models.DecimalField(max_digits=10, decimal_places=3)
    reason = models.TextField()
    order_id = models.UUIDField(null=True, blank=True)
    lot_id = models.BigIntegerField(null=True, blank=True)
    staff_ref = models.TextField(null=True, blank=True)  # noqa: DJ001
    note = models.TextField(null=True, blank=True)  # noqa: DJ001
    via_product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="+",
        db_column="via_product_id",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "stock_movements"
        constraints = [
            CheckConstraint(condition=~Q(delta=0), name="stock_movements_delta_not_zero"),
        ]

    def __str__(self) -> str:
        return f"{self.delta} of {self.product_id} ({self.reason})"


class Supplier(ReadOnlyModel):
    """Who the store buys from (`public.suppliers`): one row each, however the name is typed.

    The database writes it with the purchase (`set_lot_supplier`) and corrects it
    (`rename_supplier`), supabase/migrations/20261230000003.
    """

    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=120)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "suppliers"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class PurchaseLot(ReadOnlyModel):
    """What the store bought at one time (`public.purchase_lots`): from whom, for how much, when.

    Only the columns the panel adds up. The movement that raised the stock carries the lot in
    `StockMovement.lot_id`. A lot that came out of cutting another one has no supplier.
    """

    id = models.BigAutoField(primary_key=True)
    supplier = models.ForeignKey(
        Supplier, on_delete=models.PROTECT, related_name="lots", null=True, blank=True
    )
    total_cost = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "purchase_lots"

    def __str__(self) -> str:
        return f"lot {self.pk}"


class StoreSettings(models.Model):
    """The store's minimum order by delivery type (`public.store_settings`, one row, id = 1).

    The rule `_create_order` enforces for every order (20261113000002): `min_order_delivery` to
    the door, `min_order_pickup` at the counter (0 = no minimum). The card checkout and the FAQ of
    the landing read the same row. With no row, the defaults of the table apply.
    """

    DEFAULT_PICKUP = Decimal("0")
    DEFAULT_DELIVERY = Decimal("150")

    id = models.IntegerField(primary_key=True, default=1)
    min_order_pickup = models.DecimalField(max_digits=10, decimal_places=2, default=DEFAULT_PICKUP)
    min_order_delivery = models.DecimalField(
        max_digits=10, decimal_places=2, default=DEFAULT_DELIVERY
    )

    class Meta:
        managed = False
        db_table = "store_settings"

    def __str__(self) -> str:
        return "store settings"

    @classmethod
    def current(cls) -> "StoreSettings":
        return cls.objects.filter(pk=1).first() or cls()

    def minimum_for(self, delivery_type: str) -> Decimal:
        return self.min_order_delivery if delivery_type == "delivery" else self.min_order_pickup


class StoreProfile(models.Model):
    """What every public page says about the store, as the admin saved it in Ajustes (one row).

    Managed, so it lives in the `django` schema like `OrderAssignment`; with no row the pages use
    `ventas.negocio.DEFAULTS`. A phone is its ten digits and the days are digits too, Monday "1"
    to Sunday "7": `ventas.negocio` writes them the way each page needs them.
    """

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    phone = models.CharField(max_length=10)
    whatsapp = models.CharField(max_length=10)
    email = models.EmailField()
    street = models.CharField(max_length=80)
    city = models.CharField(max_length=80)
    open_days = models.CharField(max_length=7)
    opens = models.TimeField()
    closes = models.TimeField()
    closed_on_holidays = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.CharField(max_length=100, blank=True)

    class Meta:
        constraints = [
            CheckConstraint(condition=Q(id=1), name="store_profile_one_row"),
            CheckConstraint(condition=Q(closes__gt=F("opens")), name="store_profile_hours"),
        ]

    def __str__(self) -> str:
        return "store profile"


class OrderAssignment(models.Model):
    """Who is dispatching an order, and for how long (T5 of panel-pedidos-y-caja).

    A managed table, like `StoreProfile`: it lives in the `django` schema, so Django owns it and
    `public` stays Supabase's. `order_id` is the id of the order in `public.orders` kept as a
    plain UUID (no foreign key across schemas). The click that moves an order to "En preparación"
    creates the row (`claim_order`); moving it to "Listo" closes it (`finish_order`); cancelling
    it, or taking it back, releases it (`release_order`). `lines_count` and `kilos` are a snapshot
    taken at the claim, so the ranking never has to read the Supabase view. The photo of a
    collaborator does not exist in Supabase (`profiles` has no avatar and Django may not read the
    name), so only `staff_name` is kept, for the initials.
    """

    order_id = models.UUIDField(unique=True, verbose_name="pedido")
    staff_ref = models.CharField(max_length=100, verbose_name="colaborador (id de Supabase)")
    staff_name = models.CharField(max_length=100, blank=True, default="", verbose_name="nombre")
    lines_count = models.PositiveIntegerField(default=0, verbose_name="productos (renglones)")
    kilos = models.DecimalField(
        max_digits=10, decimal_places=3, default=Decimal("0"), verbose_name="kilos"
    )
    # Dealt out by the store (`cuentas.turnos`); taken by hand or given by the owner otherwise.
    automatic = models.BooleanField(default=False, verbose_name="lo asignó la tienda")
    started_at = models.DateTimeField(default=timezone.now, verbose_name="tomado el")
    finished_at = models.DateTimeField(null=True, blank=True, verbose_name="terminado el")
    released_at = models.DateTimeField(null=True, blank=True, verbose_name="liberado el")

    class Meta:
        ordering = ["-started_at"]
        verbose_name = "asignación de pedido"
        verbose_name_plural = "asignaciones de pedidos"
        indexes = [
            models.Index(fields=["finished_at", "staff_ref"], name="ventas_assign_fin_staff_idx"),
        ]
        constraints = [
            CheckConstraint(
                condition=GreaterThanOrEqual(Length(Trim("staff_ref")), 1),
                name="ventas_assign_staff_not_empty",
            ),
            CheckConstraint(condition=Q(kilos__gte=0), name="ventas_assign_kilos_not_negative"),
            CheckConstraint(
                condition=Q(finished_at__isnull=True) | Q(finished_at__gte=F("started_at")),
                name="ventas_assign_end_after_start",
            ),
            CheckConstraint(
                condition=Q(finished_at__isnull=True) | Q(released_at__isnull=True),
                name="ventas_assign_not_finished_and_released",
            ),
        ]

    def __str__(self) -> str:
        return f"order {self.order_id} -> {self.staff_name or self.staff_ref}"

    @property
    def duration(self):
        """How long the order took, or None while it is still open."""
        if self.finished_at is None:
            return None
        return self.finished_at - self.started_at


class OrderRoute(models.Model):
    """Who takes an order to its door, and since when. The one who prepares it is `OrderAssignment`.

    A managed table of the `django` schema, one row per order. Leaving with the order creates it
    (`take_route`), and whoever leaves first keeps it; the delivery closes it (`finish_route`). A
    cancel, or a move the store refused, lets it go (`release_route`) for another person to take.
    """

    order_id = models.UUIDField(unique=True, verbose_name="pedido")
    staff_ref = models.CharField(max_length=100, verbose_name="quien reparte (id de Supabase)")
    staff_name = models.CharField(max_length=100, blank=True, default="", verbose_name="nombre")
    left_at = models.DateTimeField(default=timezone.now, verbose_name="salió el")
    delivered_at = models.DateTimeField(null=True, blank=True, verbose_name="entregado el")
    released_at = models.DateTimeField(null=True, blank=True, verbose_name="liberado el")

    class Meta:
        ordering = ["-left_at"]
        verbose_name = "ruta de un pedido"
        verbose_name_plural = "rutas de los pedidos"
        indexes = [
            models.Index(fields=["staff_ref", "delivered_at"], name="ventas_route_staff_idx"),
        ]
        constraints = [
            CheckConstraint(
                condition=GreaterThanOrEqual(Length(Trim("staff_ref")), 1),
                name="ventas_route_staff_not_empty",
            ),
            CheckConstraint(
                condition=Q(delivered_at__isnull=True) | Q(released_at__isnull=True),
                name="ventas_route_not_delivered_and_released",
            ),
        ]

    def __str__(self) -> str:
        return f"order {self.order_id} -> {self.staff_name or self.staff_ref}"


class PhonePoints(models.Model):
    """Points earned by a sale identified only by a phone number (T12 of panel-pedidos-y-caja).

    A managed table of the `django` schema. One row per order (`order_id` is unique: an order earns
    once), kept as a plain UUID of `public.orders`, with no foreign key across schemas. `phone` is
    the canonical ten digits (`ventas.puntos_telefono`). A row is `pending` while nobody owns the
    phone and `credited` once the points went to a web account through the existing
    `adjust_loyalty_points` door; `account_id` and `credited_at` are then set. It is `waiting`
    while the order is not paid yet and `void` once the order is cancelled: neither counts. The
    balance and the history of an account stay in Supabase's `loyalty_movements`.
    """

    class Status(models.TextChoices):
        WAITING = "waiting", "en espera del pago"
        PENDING = "pending", "pendiente"
        CREDITED = "credited", "acreditado a una cuenta"
        VOID = "void", "retirado"

    phone = models.CharField(max_length=10, verbose_name="teléfono")
    order_id = models.UUIDField(unique=True, verbose_name="pedido")
    order_total = models.DecimalField(max_digits=12, decimal_places=2, verbose_name="total (MXN)")
    points = models.PositiveIntegerField(verbose_name="puntos")
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING, verbose_name="estado"
    )
    account_id = models.UUIDField(null=True, blank=True, verbose_name="cuenta (id de Supabase)")
    credited_at = models.DateTimeField(null=True, blank=True, verbose_name="acreditado el")
    staff_ref = models.CharField(max_length=100, blank=True, default="", verbose_name="vendedor")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="creado el")

    class Meta:
        ordering = ["id"]
        verbose_name = "puntos por teléfono"
        verbose_name_plural = "puntos por teléfono"
        indexes = [models.Index(fields=["phone", "status"], name="ventas_phonepts_phone_st_idx")]
        constraints = [
            CheckConstraint(
                condition=Q(phone__regex=r"^[2-9][0-9]{9}$"), name="ventas_phonepts_phone"
            ),
            CheckConstraint(condition=Q(points__gte=1), name="ventas_phonepts_points_positive"),
            CheckConstraint(
                condition=Q(order_total__gte=0), name="ventas_phonepts_total_not_negative"
            ),
            CheckConstraint(
                condition=(
                    Q(status="pending", account_id__isnull=True, credited_at__isnull=True)
                    | Q(status="credited", account_id__isnull=False, credited_at__isnull=False)
                    # Waiting may remember the account the cashier confirmed; taken back keeps
                    # what it had, so a reversal that failed can be tried again.
                    | Q(status="waiting", credited_at__isnull=True)
                    | Q(status="void")
                ),
                name="ventas_phonepts_status_matches_account",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.points} points of order {self.order_id} ({self.status})"


def initials_of(name: str) -> str:
    """The first letter of the first and of the last word of a name, upper case; "?" when empty.

    The panel shows these where a photo would go: there is no photo to show.
    """
    words = name.split()
    if not words:
        return "?"
    letters = words[0][0] if len(words) == 1 else words[0][0] + words[-1][0]
    return letters.upper()


def claim_order(
    order_id,
    staff_ref: str,
    *,
    staff_name: str = "",
    lines_count: int = 0,
    kilos: Decimal = Decimal("0"),
    automatic: bool = False,
    now=None,
) -> OrderAssignment:
    """Record that `staff_ref` took the order; the first claim wins and a repeat changes nothing."""
    row, _ = OrderAssignment.objects.get_or_create(
        order_id=order_id,
        defaults={
            "staff_ref": staff_ref,
            "staff_name": staff_name[:100],
            "lines_count": lines_count,
            "kilos": kilos,
            "automatic": automatic,
            "started_at": now or timezone.now(),
        },
    )
    return row


def finish_order(order_id, *, now=None) -> OrderAssignment | None:
    """Close the assignment of an order. None when nobody took it or it was released.

    The first end is kept: finishing twice changes nothing.
    """
    row = OrderAssignment.objects.filter(order_id=order_id, released_at__isnull=True).first()
    if row is not None and row.finished_at is None:
        row.finished_at = now or timezone.now()
        row.save(update_fields=["finished_at"])
    return row


def release_order(order_id, *, now=None) -> OrderAssignment | None:
    """Drop an open assignment (the order was cancelled): it counts for nobody. Rows are kept."""
    row = OrderAssignment.objects.filter(order_id=order_id).first()
    if row is not None and row.finished_at is None and row.released_at is None:
        row.released_at = now or timezone.now()
        row.save(update_fields=["released_at"])
    return row


def take_order(order_id, staff_ref: str, **snapshot) -> OrderAssignment:
    """Take an order nobody has. Read `staff_ref` in the answer: the first one keeps it.

    Two people can press at once: the unique `order_id` decides between two new rows, and the
    condition of the update between two who go for one that was let go.
    """
    row = claim_order(order_id, staff_ref, **snapshot)
    if row.released_at is not None:
        OrderAssignment.objects.filter(pk=row.pk, released_at__isnull=False).update(
            staff_ref=staff_ref,
            staff_name=snapshot.get("staff_name", "")[:100],
            automatic=snapshot.get("automatic", False),
            started_at=timezone.now(),
            finished_at=None,
            released_at=None,
        )
        row.refresh_from_db()
    return row


def take_route(order_id, staff_ref: str, *, staff_name: str = "") -> OrderRoute:
    """Leave with an order. Read `staff_ref` in the answer: whoever left first keeps it."""
    row, _created = OrderRoute.objects.get_or_create(
        order_id=order_id, defaults={"staff_ref": staff_ref, "staff_name": staff_name[:100]}
    )
    if row.released_at is not None:
        OrderRoute.objects.filter(pk=row.pk, released_at__isnull=False).update(
            staff_ref=staff_ref,
            staff_name=staff_name[:100],
            left_at=timezone.now(),
            released_at=None,
        )
        row.refresh_from_db()
    return row


def finish_route(order_id) -> None:
    """Close the route of a delivered order. The first moment is kept."""
    OrderRoute.objects.filter(
        order_id=order_id, delivered_at__isnull=True, released_at__isnull=True
    ).update(delivered_at=timezone.now())


def release_route(order_id) -> None:
    """Let go of an order that did not leave after all, or that was cancelled on the road."""
    OrderRoute.objects.filter(
        order_id=order_id, delivered_at__isnull=True, released_at__isnull=True
    ).update(released_at=timezone.now())


def assignees_for(order_ids) -> dict:
    """`{order_id: OrderAssignment}` for the orders that someone took: one query for the board."""
    ids = list(order_ids)
    if not ids:
        return {}
    rows = OrderAssignment.objects.filter(order_id__in=ids, released_at__isnull=True)
    return {row.order_id: row for row in rows}


@dataclass(frozen=True)
class CollaboratorRank:
    """One bar of the ranking. `share` is orders / the leader's orders, from 0 to 1."""

    rank: int
    staff_ref: str
    name: str
    initials: str
    orders: int
    lines: int
    kilos: Decimal
    avg_seconds: int | None
    in_progress: int
    share: Decimal


def _seconds(value) -> int | None:
    if value is None:
        return None
    if isinstance(value, timedelta):
        return round(value.total_seconds())
    return round(value / 1_000_000)  # SQLite hands back microseconds


def collaborator_ranking(since, until=None, *, limit: int | None = None) -> list[CollaboratorRank]:
    """Rank collaborators by the orders they finished with `since <= finished_at < until`.

    Order: more orders, then more lines (products), then a shorter average time, then name.
    `in_progress` counts the orders a collaborator holds open now, whatever the window. An empty
    list means nobody dispatched anything.
    """
    window = {"finished_at__gte": since}
    if until is not None:
        window["finished_at__lt"] = until
    spent = ExpressionWrapper(F("finished_at") - F("started_at"), output_field=DurationField())
    done = {
        row["staff_ref"]: row
        for row in OrderAssignment.objects.filter(**window)
        .order_by()
        .values("staff_ref")
        .annotate(orders=Count("id"), lines=Sum("lines_count"), kilos=Sum("kilos"), avg=Avg(spent))
    }
    open_now = {
        row["staff_ref"]: row["n"]
        for row in OrderAssignment.objects.filter(
            finished_at__isnull=True, released_at__isnull=True
        )
        .order_by()
        .values("staff_ref")
        .annotate(n=Count("id"))
    }
    refs = set(done) | set(open_now)
    names = {}  # the latest non-empty name each collaborator gave
    for staff_ref, staff_name in (
        OrderAssignment.objects.filter(staff_ref__in=refs)
        .exclude(staff_name="")
        .order_by("started_at")
        .values_list("staff_ref", "staff_name")
    ):
        names[staff_ref] = staff_name
    rows = []
    for ref in refs:
        row = done.get(ref, {})
        name = names.get(ref, "")
        rows.append(
            {
                "staff_ref": ref,
                "name": name,
                "initials": initials_of(name),
                "orders": row.get("orders", 0),
                "lines": row.get("lines") or 0,
                "kilos": row.get("kilos") or Decimal("0"),
                "avg_seconds": _seconds(row.get("avg")),
                "in_progress": open_now.get(ref, 0),
            }
        )
    rows.sort(
        key=lambda r: (
            -r["orders"],
            -r["lines"],
            r["avg_seconds"] is None,
            r["avg_seconds"] or 0,
            r["name"].lower(),
            r["staff_ref"],
        )
    )
    if limit is not None:
        rows = rows[:limit]
    leader = rows[0]["orders"] if rows else 0
    ranked = []
    for position, r in enumerate(rows, start=1):
        share = (
            (Decimal(r["orders"]) / Decimal(leader)).quantize(Decimal("0.001"))
            if leader
            else Decimal("0")
        )
        ranked.append(CollaboratorRank(rank=position, share=share, **r))
    return ranked


class ChargeKey(models.Model):
    """The key of one ticket of the counter, so the same charge sent twice is one sale.

    A managed table of the `django` schema. The row is written in the transaction that creates the
    order (`ventas.services.register_ticket`), and keeps what the first answer said.
    `fingerprint` is a digest of the ticket (lines, channel, phone); `order_id` is a plain UUID of
    `public.orders`, empty only inside that transaction.
    """

    key = models.UUIDField(unique=True, verbose_name="clave del ticket")
    order_id = models.UUIDField(null=True, blank=True, verbose_name="pedido")
    fingerprint = models.CharField(max_length=64, verbose_name="huella del ticket")
    paid = models.BooleanField(default=False, verbose_name="pagado")
    quote = models.JSONField(null=True, blank=True, verbose_name="cuenta impresa")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="creado el")

    class Meta:
        verbose_name = "clave de ticket"
        verbose_name_plural = "claves de ticket"

    def __str__(self) -> str:
        return f"ticket {self.key} -> order {self.order_id}"


class FinalRecordError(Exception):
    """Raised when code tries to change or erase a row that is written only once."""


class FinalQuerySet(models.QuerySet):
    def _refuse(self, *args, **kwargs):
        raise FinalRecordError(f"{self.model.__name__} is written once and stays as it is.")

    update = bulk_update = update_or_create = delete = _refuse


class FinalModel(models.Model):
    """A row that is written once: neither its page nor any other code changes or erases it."""

    objects = FinalQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise FinalRecordError(f"{type(self).__name__} is written once and stays as it is.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise FinalRecordError(f"{type(self).__name__} is written once and stays as it is.")


class CashClose(FinalModel):
    """One cash close («corte de caja»): what the store charged since the last one, counted.

    A managed table of the `django` schema, like its two children. `number` is unique, so of two
    closes sent at the same time the database keeps one (`ventas.corte.close`).
    """

    number = models.PositiveIntegerField(unique=True, verbose_name="número")
    since = models.DateTimeField(verbose_name="desde")
    until = models.DateTimeField(verbose_name="hasta")
    closed_by = models.CharField(max_length=100, blank=True, default="", verbose_name="quién cerró")
    closed_by_name = models.CharField(max_length=100, blank=True, default="", verbose_name="nombre")
    opening_cash = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0"), verbose_name="abrió con"
    )
    cash_out = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0"), verbose_name="se sacó de la caja"
    )
    cash_out_reason = models.CharField(
        max_length=120, blank=True, default="", verbose_name="para qué se sacó"
    )
    note = models.TextField(blank=True, default="", verbose_name="nota")
    # What the web charged meanwhile, as it was then: it is shown apart and nobody counts it.
    online_sales = models.PositiveIntegerField(default=0, verbose_name="pedidos en línea")
    online_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0"), verbose_name="pagado en línea"
    )

    class Meta:
        ordering = ["-number"]
        verbose_name = "corte de caja"
        verbose_name_plural = "cortes de caja"
        constraints = [
            CheckConstraint(condition=Q(until__gte=F("since")), name="ventas_close_in_order"),
            CheckConstraint(
                condition=Q(opening_cash__gte=0) & Q(cash_out__gte=0),
                name="ventas_close_cash_not_negative",
            ),
            CheckConstraint(
                condition=Q(cash_out=0) | ~Q(cash_out_reason=""),
                name="ventas_close_cash_out_says_why",
            ),
        ]

    def __str__(self) -> str:
        return f"close {self.number} ({self.until:%Y-%m-%d %H:%M})"

    @property
    def difference(self) -> Decimal:
        """Pesos over (positive) or missing (negative) in what was counted. Dollars go apart."""
        return sum(
            (one.difference for one in self.counts.all() if one.in_pesos and one.was_counted),
            Decimal("0"),
        )


class CashMethod(models.TextChoices):
    """How the money came in. Dollars are only the cash ones: a card in dollars pays in pesos."""

    CASH = "efectivo", "Efectivo"
    CARD = "tarjeta", "Terminal"
    TRANSFER = "transferencia", "Transferencias"
    DOLLARS = "dolares", "Dólares en efectivo"
    UNKNOWN = "", "Sin indicar"


class CashCount(FinalModel):
    """One line of a close: what there should be by one way of paying, and what there was."""

    close = models.ForeignKey(
        CashClose, on_delete=models.PROTECT, related_name="counts", verbose_name="corte"
    )
    method = models.CharField(
        max_length=20, blank=True, choices=CashMethod.choices, verbose_name="forma de pago"
    )
    sales = models.PositiveIntegerField(default=0, verbose_name="ventas")
    expected = models.DecimalField(max_digits=12, decimal_places=2, verbose_name="debía haber")
    # Empty when nobody checked it: that is neither a match nor a shortage.
    counted = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, verbose_name="se contó"
    )

    class Meta:
        ordering = ["pk"]
        verbose_name = "cuenta del corte"
        verbose_name_plural = "cuentas del corte"
        constraints = [
            models.UniqueConstraint(fields=["close", "method"], name="ventas_count_once"),
            CheckConstraint(
                condition=Q(counted__isnull=True) | Q(counted__gte=0),
                name="ventas_count_not_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"close {self.close_id}: {self.get_method_display()}"

    @property
    def in_pesos(self) -> bool:
        return self.method != CashMethod.DOLLARS

    @property
    def was_counted(self) -> bool:
        return self.counted is not None

    @property
    def difference(self) -> Decimal | None:
        return self.counted - self.expected if self.was_counted else None


class CashMovement(FinalModel):
    """One sale inside a close, or the money returned of a sale of an earlier one.

    `order_id` is the id of the order in `public.orders`, a plain UUID (no foreign key across
    schemas). It is unique together with `kind`: a sale enters one close and no other.
    """

    class Kind(models.TextChoices):
        SALE = "venta", "Venta"
        RETURN = "devolucion", "Devolución"

    close = models.ForeignKey(
        CashClose, on_delete=models.PROTECT, related_name="movements", verbose_name="corte"
    )
    order_id = models.UUIDField(verbose_name="pedido")
    kind = models.CharField(max_length=10, choices=Kind.choices, verbose_name="tipo")
    method = models.CharField(
        max_length=20, blank=True, choices=CashMethod.choices, verbose_name="forma de pago"
    )
    # In the money it was paid with: dollars for the cash in dollars, pesos for the rest.
    amount = models.DecimalField(max_digits=12, decimal_places=2, verbose_name="importe")
    amount_mxn = models.DecimalField(max_digits=12, decimal_places=2, verbose_name="en pesos")
    staff_ref = models.CharField(max_length=100, blank=True, default="", verbose_name="quién cobró")
    sold_at = models.DateTimeField(verbose_name="cobrada el")

    class Meta:
        ordering = ["sold_at", "pk"]
        verbose_name = "movimiento del corte"
        verbose_name_plural = "movimientos del corte"
        constraints = [
            models.UniqueConstraint(fields=["order_id", "kind"], name="ventas_movement_once"),
            CheckConstraint(
                condition=Q(kind="venta", amount_mxn__gte=0)
                | Q(kind="devolucion", amount_mxn__lte=0),
                name="ventas_movement_sign_of_its_kind",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} {self.order_id}"
