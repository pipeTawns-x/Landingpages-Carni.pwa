"""Packages: what each one brings, what it is worth, and the products the admin puts on the landing.

The panel writes through this module and the store reads through it, so the rules live once:

* a line that is counted is a product of the catalogue, in that product's own unit; a free text is
  only for what the store does not count;
* a package never brings another package;
* a package has no stock of its own: how many can be sold comes from its products;
* a section of the landing holds a few products, and only the active ones are shown.

The store of record is Supabase (`supabase/migrations/20261222000001_paquetes_y_portada.sql`),
which repeats these rules as constraints and takes the stock when a package is paid.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from inventory.models import CENTS, LandingPick, Package, PackageItem, Product, Promotion

MAX_LINES = 30
MAX_AMOUNT = Decimal("1000")
NAME_MAX_LENGTH = 80
DETAIL_MAX_LENGTH = 60
MILLI = Decimal("0.001")

# How many products fit in each section: the carousel is drawn for three photos, the other two are
# rows of four.
SECTION_LIMITS = {
    LandingPick.Section.CAROUSEL: 3,
    LandingPick.Section.NEW: 4,
    LandingPick.Section.POPULAR: 4,
}


@dataclass(frozen=True)
class Line:
    """One line of a package, already checked."""

    product: Product | None
    name: str
    amount: Decimal
    unit: str
    detail: str
    is_extra: bool


def stocked() -> QuerySet[Product]:
    """The products with a stock of their own to receive, count and buy: all but the packages."""
    return Product.objects.filter(package__isnull=True)


def is_package(product: Product) -> bool:
    return Package.objects.filter(pk=product.pk).exists()


def unit_of(product: Product) -> str:
    """The unit a package counts `product` in: the one its stock is kept in."""
    if product.price_unit == Product.PriceUnit.KG and product.stock_unit != "piece":
        return PackageItem.Unit.KG
    if product.price_unit == Product.PriceUnit.PACKAGE:
        return PackageItem.Unit.PACKAGE
    return PackageItem.Unit.PIECE


def _amount(raw: object, where: str) -> Decimal:
    try:
        amount = Decimal(str(raw).strip())
    except InvalidOperation:
        amount = Decimal("NaN")
    if not amount.is_finite() or not 0 < amount <= MAX_AMOUNT:
        raise ValidationError(f"{where}: escribe una cantidad mayor que cero.")
    if amount != amount.quantize(MILLI):
        raise ValidationError(f"{where}: usa como máximo tres decimales.")
    return amount


def _text(raw: object, limit: int, where: str) -> str:
    text = " ".join(str(raw or "").replace("\x00", "").split())
    if len(text) > limit:
        raise ValidationError(f"{where}: usa como máximo {limit} caracteres.")
    return text


def clean_lines(raw_lines: object) -> list[Line]:
    """Check the lines the builder sent and return them, or raise a ValidationError to show.

    Each raw line is `{"product": id or null, "name", "amount", "unit", "detail", "is_extra"}`. The
    unit of a product is its own and what the browser sent for it is ignored.
    """
    if not isinstance(raw_lines, list) or not all(isinstance(raw, dict) for raw in raw_lines):
        raise ValidationError("No se pudo leer el contenido del paquete. Vuelve a armarlo.")
    if not raw_lines:
        raise ValidationError("Agrega por lo menos un producto al paquete.")
    if len(raw_lines) > MAX_LINES:
        raise ValidationError(f"Un paquete lleva como máximo {MAX_LINES} renglones.")

    ids = [raw.get("product") for raw in raw_lines if raw.get("product") not in (None, "")]
    if not all(str(pk).isascii() and str(pk).isdigit() and len(str(pk)) <= 9 for pk in ids):
        raise ValidationError("No se pudo leer el contenido del paquete. Vuelve a armarlo.")
    products = Product.objects.select_related("package").in_bulk([int(pk) for pk in ids])

    lines, seen = [], set()
    for number, raw in enumerate(raw_lines, start=1):
        where = f"Renglón {number}"
        product = None
        if raw.get("product") not in (None, ""):
            product = products.get(int(raw["product"]))
            if product is None:
                raise ValidationError(f"{where}: ese producto ya no existe.")
            where = product.name
            if hasattr(product, "package"):
                raise ValidationError(f"{where} ya es un paquete: agrega sus cortes uno por uno.")
            if product.pk in seen:
                raise ValidationError(f"{where} está repetido: junta las cantidades en un renglón.")
            seen.add(product.pk)
        amount = _amount(raw.get("amount"), where)
        name = "" if product else _text(raw.get("name"), NAME_MAX_LENGTH, where)
        if product is None and not name:
            raise ValidationError(f"{where}: escribe qué es.")
        unit = unit_of(product) if product else raw.get("unit")
        if unit not in PackageItem.Unit.values:
            raise ValidationError(f"{where}: elige una unidad.")
        if unit != PackageItem.Unit.KG and amount != amount.to_integral_value():
            raise ValidationError(f"{where} se cuenta por pieza: usa un número entero.")
        lines.append(
            Line(
                product=product,
                name=name,
                amount=amount,
                unit=str(unit),
                detail=_text(raw.get("detail"), DETAIL_MAX_LENGTH, where),
                is_extra=raw.get("is_extra") is True,
            )
        )
    return lines


def save_package(product: Product, serves: int | None, lines: list[Line]) -> Package:
    """Make `product` a package with these lines, replacing the ones it had.

    Orders already placed keep what they bought: the store copies the lines when an order is born.
    """
    with transaction.atomic():
        # A package counts nothing of its own; its products do.
        product.price_unit = Product.PriceUnit.PACKAGE
        product.track_stock = False
        product.stock = Decimal("0")
        if not product.image_url:
            # Until the package has a photo of its own, it shows the one of its first cut.
            photos = (line.product.image_url for line in lines if line.product)
            product.image_url = next((photo for photo in photos if photo), product.image_url)
        product.save()
        package, _ = Package.objects.update_or_create(product=product, defaults={"serves": serves})
        package.items.all().delete()
        PackageItem.objects.bulk_create(
            PackageItem(
                package=package,
                product=line.product,
                name=line.name,
                amount=line.amount,
                unit=line.unit,
                detail=line.detail,
                is_extra=line.is_extra,
                position=position,
            )
            for position, line in enumerate(lines)
        )
    return package


def contents(product: Product) -> list[PackageItem]:
    """The lines of a package in order, or an empty list when the product is not one."""
    package = getattr(product, "package", None)
    return [] if package is None else list(package.items.all())


def brought_by(product: Product) -> list[str]:
    """The names of the packages that bring this product, in order."""
    found = Product.objects.filter(package__items__product=product)
    return list(found.order_by("name").values_list("name", flat=True).distinct())


def parts_total(lines: list[Line] | list[PackageItem]) -> Decimal:
    """What the products of a package cost bought one by one, at today's list price."""
    total = sum(
        (line.product.price_per_kg * line.amount for line in lines if line.product), start=0
    )
    return Decimal(total).quantize(CENTS, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Supply:
    """What the products of a package allow today, for the words the store shows.

    `state` is the availability of the part that is hardest to get, with the rule the database
    applies before charging: a part out until notice, or taken out of the catalogue, stops the
    package; one that opens later makes it wait until `available_from`. `units` is how many
    packages the stock covers, or None when none of its products is counted.
    """

    state: str
    available_from: datetime | None
    units: int | None


def supply(product: Product) -> Supply | None:
    """What the store can say about a package, or None when the product is not one."""
    if getattr(product, "package", None) is None:
        return None
    now = timezone.now()
    out, opens, units = False, None, []
    for line in contents(product):
        part = line.product
        if part is None:
            continue
        if not part.is_active or part.availability == "out_until_notice":
            out = True
        elif part.availability == "available_from" and part.available_from > now:
            opens = max(opens or part.available_from, part.available_from)
        # A cut taken from another piece is limited by what both have.
        source = part.source_product
        if part.track_stock or source is not None:
            stock = part.stock if part.track_stock else Decimal("0")
            stock = max(stock + (source.stock if source else 0), Decimal("0"))
            units.append(int((stock / line.amount).to_integral_value(ROUND_FLOOR)))
    state = "out_until_notice" if out else "available_from" if opens else "available"
    return Supply(state, None if out else opens, min(units) if units else None)


def available_units(product: Product) -> int | None:
    """How many of this package the stock covers, or None when nobody counts its products.

    The number is a guide for the page: a paid order is never refused, it owes the rest.
    """
    found = supply(product)
    return None if found is None else found.units


def picks(section: str) -> list[Product]:
    """The products the admin chose for a section of the landing that the store sells now."""
    chosen = (
        LandingPick.objects.filter(
            section=section, product__is_active=True, product__category__is_active=True
        )
        .select_related("product__category", "product__spec", "product__package")
        .prefetch_related("product__package__items", Promotion.of_today("product__promotions"))
        .order_by("position", "pk")[: SECTION_LIMITS[section]]
    )
    return [pick.product for pick in chosen]


def sections_of(product: Product) -> list[str]:
    return list(LandingPick.objects.filter(product=product).values_list("section", flat=True))


def save_picks(product: Product, sections: list[str]) -> None:
    """Show `product` in exactly these sections; raise a ValidationError when one is full.

    The landing is made of photos, so a product without one is refused instead of being left out
    of the page in silence.
    """
    unknown = set(sections) - set(LandingPick.Section.values)
    if unknown:
        raise ValidationError("Esa sección de la portada no existe.")
    if sections and not product.image_src:
        raise ValidationError("Ponle una foto antes de mostrarlo en la portada.")
    with transaction.atomic():
        LandingPick.objects.filter(product=product).exclude(section__in=sections).delete()
        current = set(sections_of(product))
        for section in LandingPick.Section:
            if section not in sections or section in current:
                continue
            others = list(
                LandingPick.objects.select_for_update()
                .filter(section=section)
                .order_by("position", "pk")
            )
            limit = SECTION_LIMITS[section]
            if len(others) >= limit:
                names = Product.objects.filter(landing_picks__in=others).values_list(
                    "name", flat=True
                )
                raise ValidationError(
                    f"«{section.label}» ya tiene {limit} productos ({', '.join(names)}). "
                    "Quita uno primero."
                )
            LandingPick.objects.create(
                section=section,
                product=product,
                position=others[-1].position + 1 if others else 0,
            )
