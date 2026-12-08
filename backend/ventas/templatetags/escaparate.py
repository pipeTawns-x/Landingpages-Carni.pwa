"""`{% ofertas_vigentes as ofertas %}`: the offers of the landing, for a template without them.

The landing view already hands `ofertas` to its template (`ventas.views.landing`); the rule lives
once in `ventas.catalog.running_offers`, and this tag only wraps it.
"""

from django import template

from ventas import catalog

register = template.Library()


@register.simple_tag
def ofertas_vigentes():
    return catalog.running_offers()


@register.simple_tag
def search_collections():
    """Public merchandise only; never manufacture a bundle from separate items."""
    from django.db.models import Q

    available = catalog.active_products().filter(stock__gt=0)
    packages = Q(price_unit="package") | Q(name__icontains="paquete")
    return (
        (
            "Productos de la semana",
            available.exclude(packages)
            .filter(category__slug__in=("carnes-rojas", "cortes-especiales", "pollo", "cerdo"))
            .order_by("-created_at", "pk")[:6],
        ),
        ("Paquetes para parrilla", available.filter(packages).order_by("name", "pk")[:6]),
    )
