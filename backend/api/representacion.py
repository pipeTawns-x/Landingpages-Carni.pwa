"""What the API says about a product.

A visitor gets what the store window shows and no more: never a cost, a supplier, a margin or
how much is left (the availability is a word). The administrator also gets what she needs to
send the product back: the list price, the stock, the minimum and whether it is for sale.
"""

from decimal import Decimal

from django.urls import reverse
from django.utils import timezone

from ventas import catalog
from ventas.templatetags.escaparate import existencias

MODES = {"money": "dinero", "weight": "peso", "pieces": "piezas"}


def _money(amount: Decimal) -> str:
    return f"{amount:.2f}"


def _number(amount: Decimal) -> str:
    """7.5 and 80, not 7.500 and 80.000."""
    return format(Decimal(amount).normalize(), "f")


def _availability(product) -> tuple[str, str | None]:
    """The state the card of the store puts in words, without the amount."""
    stock = existencias(product)
    if stock["state"] == "out_until_notice":
        return "sin_stock", None
    if stock["state"] == "available_from":
        opens = timezone.localtime(stock["available_from"])
        return "disponible_a_partir_de", opens.strftime("%H:%M")
    if stock["amount"] is None:
        return "se_arma_al_pedir", None
    if stock["amount"] <= 0:
        return "segundo_lote", None
    return "disponible", None


def producto(product, *, admin: bool = False) -> dict:
    """One product as JSON. `product` comes with its category and its price of today."""
    discounted = product.sale_price is not None
    availability, available_from = _availability(product)
    per_pound = product.current_price_per_lb if product.unit_label == "kg" else None
    package = getattr(product, "package", None)
    data = {
        "id": product.pk,
        "nombre": product.name,
        "descripcion": product.description or "",
        "categoria": {
            "id": product.category_id,
            "slug": product.category.slug,
            "nombre": product.category.name,
        },
        "imagen": product.image_src,
        "url": reverse("ventas:producto", args=[product.pk]),
        "unidad": product.unit_label,
        "precio": _money(product.current_price),
        "precio_antes": _money(product.price_per_kg) if discounted else None,
        "precio_libra": None if per_pound is None else _money(per_pound),
        "disponibilidad": availability,
        "disponible_desde": available_from,
        "formas_de_venta": [MODES[mode] for mode in catalog.sale_modes(product)],
        "para_personas": package.serves if package is not None else None,
    }
    if admin:
        data |= {
            "precio_lista": _money(product.price_per_kg),
            "cantidad_minima": _number(product.min_quantity_kg),
            "existencia": _number(product.stock),
            "activo": product.is_active,
        }
    return data
