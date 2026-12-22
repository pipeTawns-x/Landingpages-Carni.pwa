"""Tags of the store window: the offers, the collections of the search and the stock of a product.

`{% ofertas_vigentes as ofertas %}` gives the offers of the landing to a template without them.
The landing view already hands `ofertas` to its template (`ventas.views.landing`); the rule lives
once in `ventas.catalog.running_offers`, and this tag only wraps it.
"""

from django import template

from inventory import packages
from ventas import catalog

register = template.Library()


@register.simple_tag
def ofertas_vigentes():
    return catalog.running_offers()


@register.simple_tag
def existencias(producto):
    """What `parciales/_existencias.html` needs to say about the stock of a product.

    It is `{state, available_from, amount, unit}`.

    A product answers with its own row. A package has no stock: it answers with what its products
    allow, and `amount` is None when nobody counts them. The owner's mark on the package itself
    goes first.
    """
    own = {
        "state": producto.availability,
        "available_from": producto.available_from,
        "amount": producto.stock,
        "unit": "piece" if producto.stock_unit == "piece" else "kg",
    }
    supply = packages.supply(producto)
    if supply is None:
        return own
    if own["state"] == "available":
        own |= {"state": supply.state, "available_from": supply.available_from}
    return own | {"amount": supply.units, "unit": "package"}


@register.simple_tag
def search_collections():
    """Public merchandise only; never manufacture a bundle from separate items.

    «Paquetes para parrilla» lists the packages built in the panel. Until there is one, it lists
    what is sold by package or is called so and has stock.
    """
    from django.db.models import Q

    built = catalog.active_products().filter(package__isnull=False).order_by("price_per_kg", "pk")
    available = catalog.active_products().filter(stock__gt=0)
    named = Q(price_unit="package") | Q(name__icontains="paquete")
    return (
        (
            "Productos de la semana",
            available.exclude(named)
            .filter(category__slug__in=("carnes-rojas", "cortes-especiales", "pollo", "cerdo"))
            .order_by("-created_at", "pk")[:6],
        ),
        (
            "Paquetes para parrilla",
            built[:6] if built.exists() else available.filter(named).order_by("name", "pk")[:6],
        ),
    )
