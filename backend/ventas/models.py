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

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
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
        """The first eight characters of the id: what the staff says out loud."""
        return str(self.pk)[:8]


ROUNDING_STEP_LABELS = {
    Decimal("0.01"): "Al centavo",
    Decimal("0.10"): "A 10 centavos",
    Decimal("0.50"): "A 50 centavos",
    Decimal("1.00"): "Al peso",
}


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
    It lives in `ventas`, which has no migrations, so mirroring it adds no migration state.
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
