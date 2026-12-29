"""Business rules for the product catalogue.

The staff views and the Django admin call these functions, so each rule is
written once and cannot drift between the two. Nothing here knows about HTTP:
callers pass values and model instances, and decide how to show the result.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import NamedTuple

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q

from inventory import packages, stock
from inventory.forms import CutSpecForm, ProductForm
from inventory.models import CutSpec, Favorite, OrderItem, Product, StoreCutSpec
from inventory.sources import InventoryError


@dataclass(frozen=True)
class PriceChange:
    """Before and after of the two product fields that need an explicit confirmation.

    A price or a minimum quantity that changes unnoticed ends up in customers'
    carts, so an edit that touches either one must be confirmed before it is
    saved. Callers read the old values *before* validating a ModelForm, because
    validation overwrites the instance in place.
    """

    old_price_per_kg: Decimal
    new_price_per_kg: Decimal
    old_min_quantity_kg: Decimal
    new_min_quantity_kg: Decimal
    # The unit the price is for: kilo, piece or package. The same number means another price
    # when the unit changes, so a new unit is confirmed like a new price.
    old_price_unit: str = ""
    new_price_unit: str = ""

    @property
    def price_changed(self) -> bool:
        return self.new_price_per_kg != self.old_price_per_kg

    @property
    def min_quantity_changed(self) -> bool:
        return self.new_min_quantity_kg != self.old_min_quantity_kg

    @property
    def unit_changed(self) -> bool:
        return self.new_price_unit != self.old_price_unit

    @property
    def needs_confirmation(self) -> bool:
        return self.price_changed or self.min_quantity_changed or self.unit_changed


class ProductReferences(NamedTuple):
    """How many Supabase rows point at a product."""

    orders: int
    favorites: int


def find_references(product: Product) -> ProductReferences:
    """Count the order items and the favorites that point at a product.

    `order_items.product_id` is ON DELETE RESTRICT and `favorites.product_id`
    is ON DELETE CASCADE, so the first number blocks a delete and the second
    one warns about what it drags along.
    """
    return ProductReferences(
        orders=OrderItem.objects.filter(product_id=product.pk).count(),
        favorites=Favorite.objects.filter(product_id=product.pk).count(),
    )


def has_stock_history(product: Product) -> bool:
    """Whether the stock ledger names the product: what came in, a count, a transfer.

    `stock_movements.product_id` is ON DELETE RESTRICT, like the order items: the ledger is never
    rewritten, so a product that was received once is switched off and not deleted.
    """
    # ventas imports this app; importing it here at load time would close the circle.
    from ventas.models import StockMovement

    return StockMovement.objects.filter(Q(product=product) | Q(via_product=product)).exists()


@dataclass(frozen=True)
class DeleteOutcome:
    """What `delete_or_deactivate` did to a product."""

    deactivated: bool
    # Favorites that went away with a deleted product. Always 0 when the
    # product was only deactivated, because then nothing was removed.
    favorites_removed: int = 0
    # The packages that bring a deactivated product, by name: they stop being
    # sold until the owner changes them, so the panel names them.
    packages: tuple[str, ...] = ()
    # Nobody ever ordered it: what keeps it is its own stock history.
    only_stock_history: bool = False


def _deactivate(
    product: Product,
    packages_with_it: tuple[str, ...] = (),
    *,
    only_stock_history: bool = False,
) -> DeleteOutcome:
    """Hide a product from the shop by turning `is_active` off."""
    product.is_active = False
    # Write only that column: a full save would put back every other value
    # as it was read, and overwrite whatever changed in the meantime.
    product.save(update_fields=["is_active"])
    return DeleteOutcome(
        deactivated=True, packages=packages_with_it, only_stock_history=only_stock_history
    )


def delete_or_deactivate(product: Product) -> DeleteOutcome:
    """Delete a product, unless it has history or goes in a package: then deactivate it.

    The database refuses to delete a product that an order item or a row of the
    stock ledger points at, and both are history worth keeping, so that product
    is hidden from the shop by turning `is_active` off. A product inside a
    package is kept too: deleting it would leave the package selling something
    it no longer brings.

    Counting the references and deleting are two separate statements, so a
    customer can place an order for the product between them. The database
    still refuses the delete then (`ON DELETE RESTRICT`), and that refusal is
    handled as the same case as an order that was already there: the product is
    deactivated instead of the panel failing with a server error.
    """
    references = find_references(product)
    packages_with_it = tuple(packages.brought_by(product))

    if references.orders or packages_with_it:
        return _deactivate(product, packages_with_it)
    if has_stock_history(product):
        return _deactivate(product, only_stock_history=True)

    try:
        # A savepoint, not just a try/except: on Postgres a statement that
        # fails poisons the surrounding transaction, so without it the
        # fallback below could not run its own UPDATE.
        with transaction.atomic():
            product.delete()
    except IntegrityError:
        return _deactivate(product)

    return DeleteOutcome(deactivated=False, favorites_removed=references.favorites)


FORM_STOCK_REASON = "Edición del producto en el panel"


def save_product(
    product_form: ProductForm, spec_form: CutSpecForm, staff_ref: str | None = None
) -> Product:
    """Save a validated product form and, when it applies, its cut spec.

    The spec table stays clean: a spec is stored only if it already exists or
    if staff filled in at least one of its fields. A zero counts as filled in.
    The photo is not handled here: the browser uploads it and the form only keeps its address.

    The stock is never written by the form itself. What the admin typed is applied as the
    difference from the stock the form showed (`stock_seen`), through `inventory.stock`, which
    locks the row and writes the `stock_movements` row. A sale made while the form was open is
    kept; a removal larger than what is left raises `InventoryError` and nothing is saved.
    """
    with transaction.atomic():
        product = product_form.save(commit=False)
        wanted = Decimal(product.stock)
        if product.pk is None:
            seen = Decimal("0")
            product.stock = seen
            product.save()
        else:
            locked = Product.objects.select_for_update().filter(pk=product.pk)
            current = locked.values_list("stock", flat=True).get()
            seen = product_form.cleaned_data.get("stock_seen")
            seen = Decimal(current) if seen is None else seen
            product.stock = current
            product.save(update_fields=_FIELDS_BUT_STOCK)
        spec = spec_form.save(commit=False)

        if spec.pk or spec_form.has_spec_data():
            spec.product = product
            spec.save()
        sync_store_spec(product, by_piece=spec_form.cleaned_data.get("sells_by_piece", False))

        delta = (wanted - seen).quantize(stock.MILLI)
        if delta:
            outcome = stock.change_stock(
                product.pk,
                "add" if delta > 0 else "remove",
                format(abs(delta), "f"),
                FORM_STOCK_REASON,
                staff_ref or "panel",
            )
            product.stock = outcome.stocks[product.pk]

    return product


_FIELDS_BUT_STOCK = [
    field.name
    for field in Product._meta.concrete_fields
    if not field.primary_key and field.name != "stock"
]


def _weight_or_none(value):
    """A weight of zero means "no weight", as in the store's table."""
    return value if value else None


def sync_store_spec(product: Product, by_piece: bool | None = None) -> None:
    """Copy the cut spec of `product` to the store and set how the store may sell it.

    `quote_cart` reads `product_cut_specs` and accepts "pieces" only when `sale_modes` lists it.
    A product priced per kilo sells by pieces when the owner said so (`by_piece`, the switch of
    the product form; None keeps what it was) and a piece has a weight; one priced per piece or
    package always sells by pieces (`Product.save` keeps that). Without a spec, nothing is copied.
    """
    spec = CutSpec.objects.filter(product=product).first()
    if spec is not None:
        StoreCutSpec.objects.update_or_create(
            product=product,
            defaults={
                "avg_piece_weight_kg": _weight_or_none(spec.avg_piece_weight_kg),
                "thickness_min_in": _weight_or_none(spec.thickness_min_in),
                "thickness_max_in": _weight_or_none(spec.thickness_max_in),
                "thickness_default_in": _weight_or_none(spec.thickness_default_in),
            },
        )
    if product.price_unit != Product.PriceUnit.KG:
        return
    if by_piece is None:
        by_piece = "pieces" in (product.sale_modes or [])
    has_weight = spec is not None and bool(spec.avg_piece_weight_kg)
    modes = ["money", "weight", "pieces"] if by_piece and has_weight else ["money", "weight"]
    if product.sale_modes != modes:
        product.sale_modes = modes
        product.save(update_fields=["sale_modes"])


STOCK_CHANGED = (
    "La existencia cambió mientras editabas (por ejemplo, una venta) y ya no alcanza para ese "
    "número. Recarga la página, revisa la existencia y guarda de nuevo. No se guardó nada."
)
STOCK_REFUSED = "No se pudo cambiar la existencia: {detail}. No se guardó nada."


def stock_refusal(error):
    """The message for a stock change the ledger refused; the whole save was rolled back."""
    if error.code == "insufficient_stock":
        return STOCK_CHANGED
    if error.code == "invalid_amount":
        return STOCK_REFUSED.format(detail="un producto por pieza se cuenta en piezas enteras")
    return STOCK_REFUSED.format(detail=error.code)


def save_landing(form, product):
    """Write the sections she marked, when the block was on the page (`LandingFields`)."""
    if form.cleaned_data["portada_shown"]:
        packages.save_picks(product, form.cleaned_data["portada"])


def save_with_landing(
    product_form: ProductForm, spec_form: CutSpecForm, staff_ref: str | None = None
) -> Product | None:
    """Save the product and its place on the landing, or neither: the errors stay on the form."""
    # ventas imports this app; importing it here at load time would close the circle.
    from ventas import services as ventas_services

    try:
        with transaction.atomic():
            product = save_product(product_form, spec_form, staff_ref)
            save_landing(product_form, product)
    except (InventoryError, ventas_services.GatewayError) as error:
        product_form.add_error("stock", stock_refusal(error))
    except ValidationError as error:
        product_form.add_error("portada", error)
    else:
        return product
    return None


def bound_data(form):
    """What a form shows for the instance it was built with, as the data a POST would carry."""
    return {name: form.initial[name] for name in form.fields if form.initial.get(name) is not None}
