"""Inventory models.

`Category` and `Product` are unmanaged mirrors of the Supabase-owned tables
`public.categories` and `public.products` (Django must never emit DDL for
them). `Promotion`, `ProductCost` and `StoreCutSpec` mirror
`public.product_promotions`, `public.product_costs` and
`public.product_cut_specs` the same way, and `Package`, `PackageItem` and `LandingPick`
mirror `public.packages`, `public.package_items` and `public.landing_picks`: what a package
brings and what the admin puts on the landing page. `OrderItem` and `Favorite` mirror
`public.order_items` and `public.favorites` read-only: the panel only counts the
rows that point at a product. `CutSpec` is the only Django-managed table in this
app and lives in the `django` schema, linked to `Product` without a DB-level
foreign key (`db_constraint=False`) so Django cannot alter a Supabase-owned
table.
"""

import json
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import NoReturn
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import CheckConstraint, F, Q
from django.utils import timezone

# 1 lb is exactly 0.45359237 kg: the one pound factor of the store. The SQL quote converts pounds
# to kilos with it, so the price per pound shown is the price per pound charged. The price the
# admin types per pound or per 100 g is converted to a price per kilo (the only one the store
# keeps) with these, rounded half up to cents.
POUND_IN_KG = Decimal("0.45359237")
CENTS = Decimal("0.01")


def price_per_lb_for(price_per_kg: Decimal) -> Decimal:
    """Convert a price per kg to a price per lb (`POUND_IN_KG`), rounded half up to cents."""
    return (price_per_kg * POUND_IN_KG).quantize(CENTS, rounding=ROUND_HALF_UP)


def price_per_kg_from(price: Decimal, unit: str) -> Decimal:
    """Convert a price typed per kilo ("kg"), per pound ("lb") or per 100 g ("g100") to per kilo."""
    if unit == "kg":
        converted = price
    elif unit == "lb":
        converted = price / POUND_IN_KG
    elif unit == "g100":
        converted = price * 10
    else:
        raise ValueError(f"Unknown price entry unit: {unit!r}")
    return converted.quantize(CENTS, rounding=ROUND_HALF_UP)


def price_equivalents(price_per_kg: Decimal) -> dict[str, Decimal]:
    """The same price per kilo, per pound and per 100 g, rounded half up to cents."""
    return {
        "kg": price_per_kg.quantize(CENTS, rounding=ROUND_HALF_UP),
        "lb": (price_per_kg * POUND_IN_KG).quantize(CENTS, rounding=ROUND_HALF_UP),
        "g100": (price_per_kg / 10).quantize(CENTS, rounding=ROUND_HALF_UP),
    }


class TextArrayField(models.Field):
    """A `text[]` column (`products.sale_modes`) that also works on the SQLite of the tests.

    PostgreSQL gets and gives a real list. Any other backend keeps the list as JSON text: the
    tests run on SQLite, where `config.test_runner.UnmanagedModelsTestRunner` creates the
    unmanaged tables. An `ArrayField` would not do, because it is PostgreSQL only.
    """

    def db_type(self, connection):
        return "text[]" if connection.vendor == "postgresql" else "text"

    def from_db_value(self, value, expression, connection):
        if isinstance(value, str):
            return json.loads(value)
        return value

    def to_python(self, value):
        return json.loads(value) if isinstance(value, str) else value

    def get_db_prep_value(self, value, connection, prepared=False):
        if value is None:
            return None
        if connection.vendor == "postgresql":
            return list(value)
        return json.dumps(list(value))


def default_sale_modes() -> list[str]:
    """The default of `products.sale_modes` in the table: money and weight."""
    return ["money", "weight"]


def store_image_url(image_url: str | None) -> str:
    """Return the address a page can load a product picture from, or "" when it has none.

    Django is the store: it serves the store's public/ folder at the root (WHITENOISE_ROOT), so a
    path such as `/img/products/tomahawk.webp` is a path of this same site and is returned as a
    root-relative path. An absolute http(s) address is kept as it is. Anything else
    (`javascript:`, `data:`, a protocol-relative `//host`, a path that climbs with `..`) is not a
    picture a page will point an <img> at. Browsers read a backslash as a slash and drop tabs and
    newlines inside an address, so a path with any of them (`/\\evil.com`, `img\\..\\x`) is
    refused too. So is a path with `%`: the browser decodes `%2e%2e`, `%2f` or `%5c` before it
    resolves the path, and no picture of the store needs one (uploads are http(s) addresses).
    """
    if not image_url or not image_url.strip():
        return ""
    address = image_url.strip()
    scheme = urlsplit(address).scheme
    if scheme in {"http", "https"}:
        return address
    if any(char in "\\%" or ord(char) < 32 or ord(char) == 127 for char in address):
        return ""
    if scheme or address.startswith("//") or ".." in address.split("/"):
        return ""
    return "/" + address.lstrip("/")


class Category(models.Model):
    """Product category. Owned by Supabase; Django only reads/writes rows."""

    name = models.TextField(verbose_name="nombre")
    slug = models.TextField(verbose_name="slug")
    # Nullable text mirrors a real Supabase column; not our schema to redesign.
    image_url = models.TextField(  # noqa: DJ001
        null=True, blank=True, verbose_name="URL de imagen"
    )
    is_active = models.BooleanField(default=True, verbose_name="activa")
    order = models.IntegerField(default=0, db_column="order", verbose_name="orden")

    class Meta:
        managed = False
        db_table = "categories"
        ordering = ["order", "name"]
        verbose_name = "categoría"
        verbose_name_plural = "categorías"

    def __str__(self) -> str:
        return self.name


class Product(models.Model):
    """Sellable product. Owned by Supabase; Django only reads/writes rows."""

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
        verbose_name="categoría",
    )
    name = models.TextField(verbose_name="nombre")
    # Nullable text mirrors a real Supabase column; not our schema to redesign.
    description = models.TextField(  # noqa: DJ001
        null=True, blank=True, verbose_name="descripción"
    )
    # `products` belongs to Supabase and has no CHECK constraints for these
    # numbers, so the validation has to live in the application.
    price_per_kg = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="precio por kg",
    )
    price_per_lb = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        editable=False,
        verbose_name="precio por lb",
        help_text="Calculado automáticamente a partir del precio por kg.",
    )
    # Nullable text mirrors a real Supabase column; not our schema to redesign.
    image_url = models.TextField(  # noqa: DJ001
        null=True, blank=True, verbose_name="URL de imagen"
    )
    # numeric(10,3) in the store since comercio-v1 A1: kilos with grams, or whole pieces.
    stock = models.DecimalField(
        max_digits=10,
        decimal_places=3,
        default=0,
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name="inventario",
    )
    is_active = models.BooleanField(default=True, verbose_name="activo")
    created_at = models.DateTimeField(auto_now_add=True, null=True, verbose_name="creado el")
    metadata = models.JSONField(default=dict, blank=True, verbose_name="metadatos")
    min_quantity_kg = models.DecimalField(
        max_digits=10,
        decimal_places=3,
        default=0,
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name="cantidad mínima (kg)",
    )

    class PriceUnit(models.TextChoices):
        """What `price_per_kg` is the price of. The values are those of the table's CHECK."""

        KG = "kg", "Por kilo"
        PIECE = "piece", "Por pieza"
        PACKAGE = "package", "Por paquete"

    price_unit = models.TextField(
        choices=PriceUnit.choices,
        default=PriceUnit.KG,
        verbose_name="unidad del precio",
    )
    # Not editable: the table ties them to `price_unit` with CHECKs, and `save()` keeps them in
    # step. They are mirrored so that the one UPDATE that changes the unit also changes them.
    stock_unit = models.TextField(default="kg", editable=False)
    sale_modes = TextArrayField(default=default_sale_modes, editable=False)
    # Whether a sale takes this product's own stock (`products.track_stock`, false by default in
    # 20261113000001). A product that does not track stock never falls short; it may still take
    # its kilos from `source_product`.
    track_stock = models.BooleanField(default=False, verbose_name="controla stock")
    # 20261128000003: "sin stock hasta nuevo aviso" or "disponible a partir de HH:MM". Written by
    # `set_product_availability` (inventory.availability); `available_from` only with that state.
    availability = models.TextField(default="available", editable=False)
    available_from = models.DateTimeField(null=True, blank=True, editable=False)
    # The source this product's sales take their kilos from (S14.2, `inventario-por-fuente.md`).
    # One level deep: the table refuses a product that is its own source.
    source_product = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="sellables",
        db_column="source_product_id",
        verbose_name="fuente",
    )

    class Meta:
        managed = False
        db_table = "products"
        ordering = ["name"]
        verbose_name = "producto"
        verbose_name_plural = "productos"

    def __str__(self) -> str:
        return self.name

    def save(self, *args: object, **kwargs: object) -> None:
        """Keep price_per_lb, stock_unit and sale_modes consistent on every save.

        The table refuses a product priced per piece or package unless it is counted in pieces
        and sold only in pieces (supabase/migrations/20261113000001, lines 107-110), so the same
        rule that migration applied to the old rows applies here: a unit other than kg means
        stock_unit "piece" and sale_modes ["pieces"]. Going back to kg undoes only that state.
        """
        self.price_per_lb = price_per_lb_for(self.price_per_kg)
        if self.price_unit != self.PriceUnit.KG:
            self.stock_unit = "piece"
            self.sale_modes = ["pieces"]
        elif self.stock_unit == "piece" or self.sale_modes == ["pieces"]:
            self.stock_unit = "kg"
            self.sale_modes = default_sale_modes()
        super().save(*args, **kwargs)

    @property
    def stock_display(self) -> str:
        """The stock without trailing zeros: 80 and 7.5, not 80.000 and 7.500."""
        return format(Decimal(self.stock).normalize(), "f")

    @property
    def unit_label(self) -> str:
        """The unit the price is for, read from `price_unit`: "kg", "pieza" or "paquete"."""
        return {"piece": "pieza", "package": "paquete"}.get(self.price_unit, "kg")

    @property
    def sale_price(self) -> Decimal | None:
        """What the discount that runs now leaves, or None when nothing lowers the price.

        It reads `running_promotions`, which `Promotion.of_today` brings with a list of products:
        a product read without it says None instead of costing one query per row.
        """
        running = getattr(self, "running_promotions", None)
        if not running:
            return None
        price = running[-1].price_for(self.price_per_kg)
        return price if price < self.price_per_kg else None

    @property
    def current_price(self) -> Decimal:
        """The price the store charges today: the one every page shows."""
        return self.price_per_kg if self.sale_price is None else self.sale_price

    @property
    def current_price_per_lb(self) -> Decimal:
        """The price of today per pound (the stored one, without a discount)."""
        return self.price_per_lb if self.sale_price is None else price_per_lb_for(self.sale_price)

    @property
    def price_equivalents(self) -> dict[str, Decimal]:
        """The saved price per kilo, per pound and per 100 g (see `price_equivalents`).

        The pound is the stored `price_per_lb`, the one the store shows, so that the panel and the
        shop never differ by a cent; it is derived with `POUND_IN_KG`.
        """
        return {**price_equivalents(self.price_per_kg), "lb": self.price_per_lb}

    @property
    def image_src(self) -> str:
        """The picture as an address the panel can load, or "" when there is none."""
        return store_image_url(self.image_url)


class ReadOnlyModelError(Exception):
    """Raised when code tries to write to a table that only Supabase may change."""


def _refuse_write(model: type[models.Model]) -> NoReturn:
    raise ReadOnlyModelError(f"{model.__name__} is read-only: its table belongs to Supabase.")


class ReadOnlyQuerySet(models.QuerySet):
    """QuerySet that refuses every write, so a mirror cannot be changed by accident."""

    def _refuse(self, *args: object, **kwargs: object) -> NoReturn:
        _refuse_write(self.model)

    create = bulk_create = bulk_update = get_or_create = update_or_create = _refuse
    update = delete = _refuse


class ReadOnlyModel(models.Model):
    """Base class for mirrors of Supabase tables that Django may read but never write.

    The `django` Postgres role only has SELECT on them, so a write would fail in
    production anyway. Refusing it in Python gives a clear message and also
    makes the tests catch it, because SQLite has no roles.
    """

    objects = ReadOnlyQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args: object, **kwargs: object) -> NoReturn:
        _refuse_write(type(self))

    def delete(self, *args: object, **kwargs: object) -> NoReturn:
        _refuse_write(type(self))


class OrderItem(ReadOnlyModel):
    """One line of an order. Owned by Supabase; the panel only counts them per product.

    Only the columns the reference check needs are mapped. `product_id` is a
    plain integer and not a ForeignKey on purpose: a relation would hook this
    table into Django's delete collector and into the admin's delete
    confirmation, and the database already enforces `ON DELETE RESTRICT`.
    """

    id = models.AutoField(primary_key=True)
    product_id = models.IntegerField()

    class Meta:
        managed = False
        db_table = "order_items"
        verbose_name = "ítem de pedido"
        verbose_name_plural = "ítems de pedido"

    def __str__(self) -> str:
        return f"order item {self.pk}"


class Favorite(ReadOnlyModel):
    """A product a customer saved. Owned by Supabase; the panel only counts them.

    The table has no `id`: its primary key is the pair (user_id, product_id).
    `product_id` is a plain integer for the same reason as in `OrderItem`. The
    database cascades the delete of a product to its favorites, and Django must
    not try to do it as well: the `django` role has no DELETE on this table.
    """

    pk = models.CompositePrimaryKey("user_id", "product_id")
    user_id = models.UUIDField()
    product_id = models.IntegerField()

    class Meta:
        managed = False
        db_table = "favorites"
        verbose_name = "favorito"
        verbose_name_plural = "favoritos"

    def __str__(self) -> str:
        return f"favorite of user {self.user_id} (product {self.product_id})"


class CutSpec(models.Model):
    """Cut/packaging specification for a product.

    Django-managed table (its own, in the `django` schema). Linked to
    `Product` via a OneToOneField with `db_constraint=False`: the relation
    is enforced at the application level only, never as a DB foreign key
    against the Supabase-owned `products` table.
    """

    class Presentation(models.TextChoices):
        PIECE = "piece", "Pieza"
        PACKAGE = "package", "Paquete"

    product = models.OneToOneField(
        Product,
        on_delete=models.CASCADE,
        primary_key=False,
        related_name="spec",
        db_constraint=False,
        verbose_name="producto",
    )
    avg_piece_weight_kg = models.DecimalField(
        max_digits=10,
        decimal_places=3,
        null=True,
        blank=True,
        verbose_name="peso promedio por pieza (kg)",
        help_text="P-20: habilita el modo de carrito por piezas.",
    )
    thickness_min_in = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="grosor mínimo (in)",
    )
    thickness_max_in = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="grosor máximo (in)",
    )
    thickness_default_in = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="grosor por defecto (in)",
    )
    supplier = models.CharField(max_length=120, blank=True, verbose_name="proveedor")
    presentation = models.CharField(
        max_length=20,
        choices=Presentation.choices,
        blank=True,
        verbose_name="presentación",
    )
    notes = models.TextField(blank=True, verbose_name="notas")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="actualizado el")

    class Meta:
        verbose_name = "especificación de corte"
        verbose_name_plural = "especificaciones de corte"
        constraints = [
            CheckConstraint(
                condition=(
                    Q(thickness_min_in__isnull=True)
                    | Q(thickness_max_in__isnull=True)
                    | Q(thickness_min_in__lte=F("thickness_max_in"))
                ),
                name="cutspec_thickness_min_lte_max",
            ),
            CheckConstraint(
                condition=(
                    Q(thickness_default_in__isnull=True)
                    | Q(thickness_min_in__isnull=True)
                    | Q(thickness_default_in__gte=F("thickness_min_in"))
                ),
                name="cutspec_thickness_default_gte_min",
            ),
            CheckConstraint(
                condition=(
                    Q(thickness_default_in__isnull=True)
                    | Q(thickness_max_in__isnull=True)
                    | Q(thickness_default_in__lte=F("thickness_max_in"))
                ),
                name="cutspec_thickness_default_lte_max",
            ),
            CheckConstraint(
                condition=Q(avg_piece_weight_kg__isnull=True) | Q(avg_piece_weight_kg__gte=0),
                name="cutspec_avg_piece_weight_non_negative",
            ),
            CheckConstraint(
                condition=Q(thickness_min_in__isnull=True) | Q(thickness_min_in__gte=0),
                name="cutspec_thickness_min_non_negative",
            ),
            CheckConstraint(
                condition=Q(thickness_max_in__isnull=True) | Q(thickness_max_in__gte=0),
                name="cutspec_thickness_max_non_negative",
            ),
            CheckConstraint(
                condition=Q(thickness_default_in__isnull=True) | Q(thickness_default_in__gte=0),
                name="cutspec_thickness_default_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"Especificación de {self.product.name}"

    def clean(self) -> None:
        super().clean()
        errors: dict[str, str] = {}
        has_min = self.thickness_min_in is not None
        has_max = self.thickness_max_in is not None

        if has_min and has_max and self.thickness_min_in > self.thickness_max_in:
            errors["thickness_min_in"] = "El grosor mínimo no puede ser mayor que el grosor máximo."

        if self.thickness_default_in is not None:
            if has_min and self.thickness_default_in < self.thickness_min_in:
                errors["thickness_default_in"] = (
                    "El grosor por defecto no puede ser menor que el grosor mínimo."
                )
            if has_max and self.thickness_default_in > self.thickness_max_in:
                errors["thickness_default_in"] = (
                    "El grosor por defecto no puede ser mayor que el grosor máximo."
                )

        if errors:
            raise ValidationError(errors)


class Promotion(models.Model):
    """A discount on one product for a window of time. Owned by Supabase (`product_promotions`).

    The `django` role has full access to the table. Postgres refuses two active windows of the
    same product that overlap (an exclusion constraint); the panel checks it first to explain why.
    `quote_cart` applies the price: a promotion counts while `starts_at <= now() < ends_at`.
    """

    class Kind(models.TextChoices):
        PERCENT = "percent", "Porcentaje"
        AMOUNT_OFF = "amount_off", "Monto menos"
        FIXED_PRICE = "fixed_price", "Precio fijo"

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="promotions", db_column="product_id"
    )
    kind = models.TextField(choices=Kind.choices)
    value = models.DecimalField(max_digits=12, decimal_places=2)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    is_active = models.BooleanField(default=True)

    class Meta:
        managed = False
        db_table = "product_promotions"
        verbose_name = "descuento"
        verbose_name_plural = "descuentos"

    def __str__(self) -> str:
        return f"{self.get_kind_display()} {self.value} · {self.product_id}"

    @classmethod
    def running(cls, now: datetime | None = None) -> models.QuerySet:
        """The ones the store charges at `now`: switched on and `starts_at <= now < ends_at`."""
        now = now or timezone.now()
        return cls.objects.filter(is_active=True, starts_at__lte=now, ends_at__gt=now)

    @classmethod
    def of_today(cls, path: str = "promotions") -> models.Prefetch:
        """What to prefetch so that each product knows its price of today (`current_price`)."""
        running = cls.running().order_by("starts_at")
        return models.Prefetch(path, queryset=running, to_attr="running_promotions")

    def price_for(self, base: Decimal) -> Decimal:
        """The price `quote_cart` charges with this promotion, for display in the panel.

        Same rule as the SQL: percent rounds to cents, a fixed price never goes above the list
        price, and nothing goes below one cent.
        """
        if self.kind == self.Kind.PERCENT:
            price = (base * (1 - self.value / 100)).quantize(CENTS, rounding=ROUND_HALF_UP)
        elif self.kind == self.Kind.AMOUNT_OFF:
            price = base - self.value
        else:
            price = min(self.value, base)
        return max(price, Decimal("0.01"))


class ProductCost(models.Model):
    """The private cost of a product (`product_costs`, owned by Supabase; never shown in the store).

    `register_purchase` writes the cost per kilo bought; the panel writes the yield of the cut,
    the share of each kilo bought that can be sold. The `django` role may insert and update it.
    """

    product = models.OneToOneField(
        Product,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="cost",
        db_column="product_id",
    )
    cost_per_kg = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    cost_per_piece = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    yield_pct = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("100"))
    updated_at = models.DateTimeField(auto_now=True)
    # Nullable text mirrors a real Supabase column; not our schema to redesign.
    updated_by = models.TextField(null=True, blank=True)  # noqa: DJ001

    class Meta:
        managed = False
        db_table = "product_costs"
        verbose_name = "costo de producto"
        verbose_name_plural = "costos de producto"

    def __str__(self) -> str:
        return f"cost of {self.product_id}"


class StoreCutSpec(models.Model):
    """The store's copy of a cut spec (`public.product_cut_specs`, owned by Supabase).

    `quote_cart` reads the weight of a piece from here, not from `CutSpec` (Django's own table,
    which the product form edits). `inventory.services.sync_store_spec` keeps the two equal.
    """

    product = models.OneToOneField(
        Product,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="store_spec",
        db_column="product_id",
    )
    avg_piece_weight_kg = models.DecimalField(max_digits=6, decimal_places=3, null=True)
    thickness_min_in = models.DecimalField(max_digits=4, decimal_places=2, null=True)
    thickness_max_in = models.DecimalField(max_digits=4, decimal_places=2, null=True)
    thickness_default_in = models.DecimalField(max_digits=4, decimal_places=2, null=True)
    # How far a piece may weigh from the standard and still count as one: "100 g ±5 g" (S14.6).
    piece_tolerance_kg = models.DecimalField(max_digits=6, decimal_places=3, null=True)

    class Meta:
        managed = False
        db_table = "product_cut_specs"
        verbose_name = "especificación de corte de la tienda"
        verbose_name_plural = "especificaciones de corte de la tienda"

    def __str__(self) -> str:
        return f"store spec of {self.product_id}"


class Package(models.Model):
    """What makes a product a package: the row says it has contents, and how many it feeds.

    A package is an ordinary product with `price_unit = "package"`, so the catalogue, the bag, the
    quote and the payment treat it like any other. It has no stock of its own: what is counted are
    the products it brings (`PackageItem`), and the store takes those from the stock when the
    package is paid. Owned by Supabase (`public.packages`).
    """

    product = models.OneToOneField(
        Product,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="package",
        db_column="product_id",
    )
    serves = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(500)],
        verbose_name="personas",
    )

    class Meta:
        managed = False
        db_table = "packages"
        verbose_name = "paquete"
        verbose_name_plural = "paquetes"

    def __str__(self) -> str:
        return f"package {self.product_id}"


def amount_text(amount: Decimal, unit: str) -> str:
    """An amount the way people say it: "1 kg", "500 g", "1.5 kg", "1 pieza", "2 paquetes"."""
    amount = Decimal(amount)
    if unit == PackageItem.Unit.KG:
        if amount < 1:
            return f"{format((amount * 1000).normalize(), 'f')} g"
        return f"{format(amount.normalize(), 'f')} kg"
    word = PackageItem.Unit(unit).label
    return f"{format(amount.normalize(), 'f')} {word}{'' if amount == 1 else 's'}"


class PackageItemManager(models.Manager):
    """A line is always read with its product: without it there is no name and no stock to show."""

    def get_queryset(self):
        return super().get_queryset().select_related("product__source_product")


class PackageItem(models.Model):
    """One line of a package. Owned by Supabase (`public.package_items`).

    `product` is what the line takes from the stock, in its own unit: kilos for a product counted
    in kilos, whole pieces for the rest. A line without a product is a text the store does not
    count (a sauce of the house); it carries its own `name` and takes nothing.
    """

    class Unit(models.TextChoices):
        KG = "kg", "kg"
        PIECE = "piece", "pieza"
        PACKAGE = "package", "paquete"

    package = models.ForeignKey(
        Package, on_delete=models.CASCADE, related_name="items", db_column="package_id"
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="in_packages",
        db_column="product_id",
    )
    name = models.TextField(blank=True, default="", verbose_name="nombre")
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=3,
        validators=[MinValueValidator(Decimal("0.001"))],
        verbose_name="cantidad",
    )
    unit = models.TextField(choices=Unit.choices, default=Unit.KG, verbose_name="unidad")
    detail = models.TextField(blank=True, default="", verbose_name="detalle")
    is_extra = models.BooleanField(default=False, verbose_name="complemento")
    position = models.PositiveSmallIntegerField(default=0, verbose_name="orden")

    objects = PackageItemManager()

    class Meta:
        managed = False
        db_table = "package_items"
        ordering = ["position", "pk"]
        verbose_name = "contenido del paquete"
        verbose_name_plural = "contenido del paquete"

    def __str__(self) -> str:
        return f"{self.amount_display} {self.title}"

    @property
    def title(self) -> str:
        """What the line is called: the product's name today, or the text of the line."""
        return self.product.name if self.product_id else self.name

    @property
    def amount_display(self) -> str:
        return amount_text(self.amount, self.unit)


class LandingPick(models.Model):
    """A product the admin puts in a section of the landing page (`public.landing_picks`).

    A section with no active pick keeps its automatic rule (`ventas.views.landing`).
    """

    class Section(models.TextChoices):
        CAROUSEL = "carousel", "Carrusel"
        NEW = "new", "Lo nuevo"
        POPULAR = "popular", "Lo que se lleva la gente"

    section = models.TextField(choices=Section.choices)
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="landing_picks", db_column="product_id"
    )
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        managed = False
        db_table = "landing_picks"
        ordering = ["section", "position", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["section", "product"], name="landing_picks_section_product_key"
            )
        ]
        verbose_name = "producto de la portada"
        verbose_name_plural = "productos de la portada"

    def __str__(self) -> str:
        return f"{self.section}: {self.product_id}"
