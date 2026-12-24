"""Read-only numbers for the Inicio of the panel (T7d, slice 1).

Everything here reads tables that already exist: `products` and `product_costs`. Nothing writes.
Money stays Decimal from the database to the template. The sales are in `ventas.views.grafica`.

Shrinkage and the stock per source come with T7b; this module does not guess them.
"""

import datetime
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

from inventory import packages

# Provisional threshold (assumption A6 of slice 1, not decided by the owner): no field holds a
# minimum per product yet, so low stock is 5 kg or less, or 5 pieces or less for a piece product.
LOW_STOCK_THRESHOLD = Decimal("5")
CENT = Decimal("0.01")
TENTH = Decimal("0.1")


def _start_of_local_day(day: datetime.date) -> datetime.datetime:
    return timezone.make_aware(datetime.datetime.combine(day, datetime.time.min))


def _priced_products():
    return packages.stocked().filter(is_active=True, price_per_kg__gt=0)


def price_margins() -> list[dict]:
    """The margin of each active product with a cost per kilo, the thinnest one first.

    The cost of a kilo that can be sold is the cost per kilo bought over the yield of the cut,
    so 200 $/kg at 80 % yield is 250 $. A negative margin is a loss (`is_loss`).
    """
    rows = []
    products = _priced_products().filter(cost__cost_per_kg__isnull=False).select_related("cost")
    for product in products:
        yield_share = (product.cost.yield_pct or Decimal("100")) / Decimal("100")
        if yield_share <= 0:
            continue
        price = product.price_per_kg
        cost = (product.cost.cost_per_kg / yield_share).quantize(CENT, ROUND_HALF_UP)
        margin = (price - cost).quantize(CENT, ROUND_HALF_UP)
        rows.append(
            {
                "id": product.pk,
                "name": product.name,
                "price_per_kg": price,
                "cost_per_kg": cost,
                "margin_mxn": margin,
                "margin_pct": (margin / price * 100).quantize(TENTH, ROUND_HALF_UP),
                "is_loss": margin < 0,
            }
        )
    rows.sort(key=lambda row: (row["margin_pct"], row["name"]))
    return rows


def products_without_cost() -> int:
    """How many active priced products have no cost per kilo yet."""
    return _priced_products().filter(cost__cost_per_kg__isnull=True).count()


def low_stock(threshold: Decimal = LOW_STOCK_THRESHOLD) -> list[dict]:
    """The active products whose stock is at or below `threshold`, the emptiest first.

    A package is not one of them: it has no stock, its cuts do.
    """
    products = (
        packages.stocked().filter(is_active=True, stock__lte=threshold).order_by("stock", "name")
    )
    return [
        {
            "id": product.pk,
            "name": product.name,
            "stock": product.stock_display,
            "unit": "pz" if product.stock_unit == "piece" else "kg",
            "is_out": product.stock <= 0,
        }
        for product in products
    ]


# The bar of the stock on the home: its length, the space between its parts, and the shortest one
# that still reads as a pill.
SHELF_BAR, SHELF_GAP, SHELF_MIN = 1000, 8, 60


def _stock_levels(stocks, threshold: Decimal) -> list[dict]:
    """How many products have enough, little and nothing, with the place of each in the bar."""
    little = f"Con poco ({threshold.normalize():f} o menos)"
    levels = [
        ("Con suficiente", "var(--color-sand)", sum(stock > threshold for stock in stocks)),
        (
            little,
            "var(--color-chart-copper)",
            sum(0 < stock <= threshold for stock in stocks),
        ),
        ("Agotados", "var(--color-red)", sum(stock <= 0 for stock in stocks)),
    ]
    drawn = [count for _, _, count in levels if count]
    free = SHELF_BAR - SHELF_GAP * (len(drawn) - 1) - SHELF_MIN * len(drawn)
    rows, x = [], 0
    for label, color, count in levels:
        width = SHELF_MIN + round(free * count / len(stocks)) if count else 0
        rows.append({"label": label, "color": color, "count": count, "x": x, "width": width})
        x += width + SHELF_GAP if count else 0
    return rows


def shelves(cuts, threshold: Decimal = LOW_STOCK_THRESHOLD) -> dict:
    """The stock of the active products, and which of the ones people buy are running out.

    `cuts` are the sales of the last days (`cortes` of `sales_by_cut`), the best seller first, and
    so is `selling`. A product nobody bought in them is not an alarm: those are only counted
    (`resting`). A package is not one of them: it has no stock, its cuts do.
    """
    products = {product.pk: product for product in packages.stocked().filter(is_active=True)}
    low = {pk for pk, product in products.items() if product.stock <= threshold}
    selling = [
        {
            "id": cut["id"],
            "name": products[cut["id"]].name,
            "photo": cut["foto"],
            "stock": products[cut["id"]].stock_display,
            "unit": "pz" if products[cut["id"]].stock_unit == "piece" else "kg",
            "is_out": products[cut["id"]].stock <= 0,
            "sold": f"{Decimal(cut['kilos']).normalize():f} kg"
            if cut["kilos"]
            else f"{cut['piezas']} pz",
        }
        for cut in cuts
        if cut["id"] in low
    ]
    return {
        "levels": _stock_levels([product.stock for product in products.values()], threshold),
        "selling": selling,
        "resting": len(low) - len(selling),
    }
