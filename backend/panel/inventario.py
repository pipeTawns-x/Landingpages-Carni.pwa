"""What the Inventario page draws: one page, five sections, one at a time (`?seccion=`).

Eduardo, 2026-12-22: «desde una misma vista podamos controlar todo lo del inventario». Productos is
the table of prices and stock; Entradas records what arrives, the counts and the cuts; Paquetes,
Descuentos and Historial are the rest. Each section has its own address, so a link, a reload or the
answer to a form lands where the work was. This module only reads: the forms are in
`views_inventario`, `views_compras` and `views_descuentos`.
"""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from math import ceil
from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.db.models import Count, DecimalField, ExpressionWrapper, F, Max, Q, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone

from inventory import packages
from inventory.models import Category, LandingPick, Product, Promotion
from inventory.search import carries
from panel.metrics import LOW_STOCK_THRESHOLD, low_stock
from ventas import services
from ventas.catalog import category_digits, search_text
from ventas.models import PurchaseLot, StockMovement, Supplier

ZERO, CENT = Decimal("0"), Decimal("0.01")
# The stock that fills the meter of a row. The number beside it says the exact amount.
METER_FULL = Decimal("40")
PRODUCTS_PAGE = 20
HISTORY_PAGE = 50
# The lots whose cost the history looks up. Older ones show no cost.
LOTS_READ = 1000

# How the forms of the page sign their notes in the ledger, which has no reason of its own for them.
RECEIVED = "Recibí"
COUNTED = "Conteo físico"


@dataclass(frozen=True)
class Section:
    """A section: its name, the short one of the phone, its icon and the action of the header."""

    label: str
    short: str
    icon: str
    action: str = ""
    action_url: str = ""
    action_short: str = ""
    action_icon: str = ""


SECTIONS = {
    "productos": Section(
        "Productos",
        "Productos",
        "M4 8l8-4 8 4v8l-8 4-8-4ZM4 8l8 4 8-4M12 12v8",
        "Nuevo producto",
        "inventory:create",
        "Producto",
        "producto",
    ),
    "entradas": Section(
        "Entradas y conteo",
        "Entradas",
        "M12 4v10M8 10.5l4 4 4-4M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4",
    ),
    "paquetes": Section(
        "Paquetes",
        "Paquetes",
        "M4 9h16v3.5H4zM5.5 12.5V20h13v-7.5M12 9v11M12 9C10.5 5 6.5 4.5 7 7c.3 1.6 3 2 5 2ZM12 9"
        "c1.5-4 5.5-4.5 5-2-.3 1.6-3 2-5 2Z",
        "Armar paquete",
        "inventory:package_create",
        "Paquete",
        "paquete",
    ),
    "descuentos": Section(
        "Descuentos",
        "Descuentos",
        "M6 18 18 6M8 10a2 2 0 1 0 0-4 2 2 0 0 0 0 4ZM16 18a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z",
    ),
    "historial": Section(
        "Historial", "Historial", "M12 8v4.5l3 1.8M4 12a8 8 0 1 0 2.4-5.7M4 4v4h4"
    ),
}


def address(section="productos", **params):
    """The address of a section. Productos is the page itself."""
    query = {} if section == "productos" else {"seccion": section}
    query |= {key: value for key, value in params.items() if value not in (None, "")}
    path = reverse("panel:inventario")
    return f"{path}?{urlencode(query)}" if query else path


def draw(request, key, **context):
    """The page with one section drawn. `context` is what the template of the section reads."""
    counts = {
        "productos": packages.stocked().filter(is_active=True).count(),
        "paquetes": Product.objects.filter(package__isnull=False, is_active=True).count(),
        "descuentos": Promotion.running().count(),
    }
    sections = [
        {
            "label": one.label,
            "short": one.short,
            "icon": one.icon,
            "url": address(name),
            "count": counts.get(name),
            "current": name == key,
        }
        for name, one in SECTIONS.items()
    ]
    return render(
        request,
        "panel/inventario.html",
        {
            "sections": sections,
            "section": SECTIONS[key],
            "section_key": key,
            "section_template": f"panel/parciales/inventario_{key}.html",
            **context,
        },
    )


def chosen_product(request, products=None):
    """The product a link brings along (`?producto=`), or None."""
    raw = request.GET.get("producto", "")
    products = Product.objects if products is None else products
    return products.filter(pk=int(raw)).first() if raw.isdecimal() and len(raw) < 16 else None


def initials(name):
    words = [word for word in name.split() if word[:1].isalnum()]
    return "".join(word[0] for word in words[:2]).upper() or "?"


def photo_of(product):
    """The photo of a row, and whether the store serves it."""
    source = product.image_src
    return {"src": source, "local": source.startswith("/"), "initials": initials(product.name)}


# ---------- Productos ----------

LEVELS = {
    "agotado": ("Sin stock", Q(stock__lte=0)),
    "bajo": ("Stock bajo", Q(stock__gt=0, stock__lte=LOW_STOCK_THRESHOLD)),
}


def _level(product):
    """The state of the stock: the same threshold as «Stock bajo» on the home."""
    if product.stock <= 0:
        return "agotado"
    return "bajo" if product.stock <= LOW_STOCK_THRESHOLD else "ok"


def _mode(product):
    """How the product is sold, in words."""
    if product.price_unit == Product.PriceUnit.PIECE:
        return "por pieza"
    return "por peso y pieza" if "pieces" in (product.sale_modes or []) else "por peso"


def product_rows(products, next_url):
    products = list(products)
    discounts = {
        promo.product_id: promo.price_for(Decimal(promo.product.price_per_kg))
        for promo in Promotion.running().filter(product__in=products).select_related("product")
    }
    rows = []
    for product in products:
        state = _level(product)
        opens = product.available_from
        rows.append(
            {
                "id": product.pk,
                "name": product.name,
                "category": product.category.name if product.category_id else "",
                "mode": _mode(product),
                "is_active": product.is_active,
                "photo": photo_of(product),
                "price": product.price_per_kg,
                "price_unit": product.unit_label,
                "discount": discounts.get(product.pk),
                "stock": product.stock_display,
                "unit": "pz" if product.stock_unit == "piece" else "kg",
                "state": state,
                "state_text": LEVELS[state][0] if state in LEVELS else "",
                "level": min(10, ceil(max(product.stock, ZERO) / METER_FULL * 10)),
                "availability": product.availability,
                "available_from": None if opens is None else timezone.localtime(opens).time(),
                "discount_url": address("descuentos", producto=product.pk),
                "availability_url": address(
                    "entradas", registrar="disponibilidad", producto=product.pk
                ),
                "next": next_url,
            }
        )
    return rows


def product_stats():
    """The numbers on top, over the whole catalogue and never over the search."""
    low = low_stock()
    out = sum(1 for row in low if row["is_out"])
    worth = ExpressionWrapper(
        F("stock") * F("price_per_kg"), output_field=DecimalField(max_digits=18, decimal_places=3)
    )
    found = packages.stocked()
    value = found.filter(is_active=True, stock__gt=0).aggregate(total=Sum(worth))["total"]
    return {
        "active": found.filter(is_active=True).count(),
        "total": found.count(),
        "low": len(low) - out,
        "out": out,
        "value": Decimal(value or 0).quantize(CENT),
        "low_url": address(estado="bajo"),
        "out_url": address(estado="agotado"),
    }


def product_filters(request):
    """The search, the category and the level of the address, as clean values."""
    level = request.GET.get("estado", "")
    return {
        "q": search_text(request.GET.get("q", "")),
        "category": category_digits(request.GET.get("category", "")),
        "estado": level if level in LEVELS else "",
    }


def find_products(filters):
    found = packages.stocked().select_related("category").order_by("name", "pk")
    if filters["q"]:
        found = found.filter(
            Q(carries("name", filters["q"])) | Q(carries("description", filters["q"]))
        )
    if filters["category"]:
        found = found.filter(category_id=int(filters["category"]))
    if filters["estado"]:
        found = found.filter(LEVELS[filters["estado"]][1], is_active=True)
    return found


def categories():
    """The categories that hold a product, with how many: a package is not one of them."""
    own = Count("products", filter=Q(products__package__isnull=True))
    return Category.objects.annotate(product_count=own).filter(product_count__gt=0)


def ledger_mismatches():
    """The products whose stock is not the sum of their movements."""
    sums = dict(
        StockMovement.objects.values("product_id")
        .annotate(total=Sum("delta"))
        .values_list("product_id", "total")
    )
    return [
        {"name": product.name, "stock": product.stock, "ledger_sum": sums.get(product.pk, ZERO)}
        for product in Product.objects.order_by("name")
        if product.stock != sums.get(product.pk, ZERO)
    ]


# ---------- Paquetes ----------


def _line_words(line):
    """A line as the shop says it: «1.5 kg de Arrachera», «2 paquetes de Tortilla», «3 Limón»."""
    amount, unit = f"{line.amount.normalize():f}", line.get_unit_display()
    name = line.product.name if line.product else line.name
    if line.unit == line.Unit.PIECE:
        return f"{amount} {name}"
    plural = "s" if line.unit == line.Unit.PACKAGE and line.amount != 1 else ""
    return f"{amount} {unit}{plural} de {name}"


def _supply_words(product):
    supply = packages.supply(product)
    if supply.state == "out_until_notice":
        return "agotado", "Le falta un producto"
    if supply.units is None:
        return "ok", "Sin límite de stock"
    if supply.units <= 0:
        return "agotado", "No alcanza el stock"
    return "ok", f"Alcanza para {supply.units}"


def package_cards():
    """Every package: what it brings and saves, how many the stock covers and where it shows."""
    found = (
        Product.objects.filter(package__isnull=False)
        .select_related("package", "category")
        .prefetch_related("package__items__product__source_product", "landing_picks")
        .order_by("-is_active", "name", "pk")
    )
    cards = []
    for product in found:
        lines = packages.contents(product)
        state, words = _supply_words(product)
        cards.append(
            {
                "id": product.pk,
                "name": product.name,
                "photo": photo_of(product),
                "price": product.price_per_kg,
                "apart": packages.parts_total(lines),
                "serves": product.package.serves,
                "lines": [_line_words(line) for line in lines],
                "is_active": product.is_active,
                "state": state,
                "state_text": words,
                "places": [
                    LandingPick.Section(pick.section).label for pick in product.landing_picks.all()
                ],
            }
        )
    return cards


def landing_places():
    """The three places of the landing the admin fills, with who is in each."""
    chosen = {}
    picks = LandingPick.objects.select_related("product__package").order_by("position", "pk")
    for pick in picks:
        product = pick.product
        page = "package_update" if hasattr(product, "package") else "update"
        chosen.setdefault(pick.section, []).append(
            {
                "name": product.name,
                "photo": photo_of(product),
                "is_active": product.is_active,
                "url": reverse(f"inventory:{page}", args=[product.pk]),
            }
        )
    return [
        {
            "label": section.label,
            "limit": packages.SECTION_LIMITS[section],
            "products": chosen.get(section.value, []),
        }
        for section in LandingPick.Section
    ]


# ---------- Historial ----------

REASONS = {
    "purchase": "Entró",
    "sale": "Venta",
    "cancel": "Cancelación",
    "adjustment": "Ajuste",
    "cut": "Despiece",
    "shrink": "Merma",
    "count": "Conteo",
    "transfer": "Traspaso",
}
BY_HAND = Q(reason="adjustment", via_product__isnull=True)
KINDS = {
    "": ("Todo", Q()),
    "entradas": ("Entradas", Q(reason="purchase") | BY_HAND & Q(note__startswith=RECEIVED)),
    "ventas": ("Ventas", Q(reason__in=("sale", "cancel"))),
    "conteos": ("Conteos", Q(reason="count") | BY_HAND & ~Q(note__startswith=RECEIVED)),
    "cortes": (
        "Despieces y traspasos",
        Q(reason__in=("cut", "transfer")) | Q(reason="adjustment", via_product__isnull=False),
    ),
    "mermas": ("Mermas", Q(reason="shrink")),
}


SUPPLIER_DAYS = 30


def suppliers():
    """Who the store buys from: what was bought and paid these thirty days, the most paid first."""
    recent = Q(lots__created_at__gte=timezone.now() - timedelta(days=SUPPLIER_DAYS))
    money = DecimalField(max_digits=12, decimal_places=2)
    found = Supplier.objects.annotate(
        purchases=Count("lots", filter=recent),
        paid=Coalesce(Sum("lots__total_cost", filter=recent), ZERO, output_field=money),
        last_at=Max("lots__created_at"),
    ).order_by("-paid", "name")
    for one in found:
        one.url = address("historial", tipo="entradas", q=one.name)
    return found


def _sellers(rows):
    """Who each purchase came from, by lot. One without a supplier is not here."""
    lots = {row.lot_id for row in rows if row.reason == "purchase"}
    bought = PurchaseLot.objects.filter(pk__in=lots, supplier__isnull=False)
    return dict(bought.values_list("pk", "supplier__name"))


def _movement(row, costs, sellers):
    """One movement in words: what happened, the note without its signature, and its cost."""
    note, what = row.note or "", REASONS.get(row.reason, row.reason)
    if row.reason == "adjustment":
        if row.via_product_id:
            what = "Traspaso"
        for sign, word in ((RECEIVED, "Entró"), (COUNTED, "Conteo")):
            if note.startswith(sign):
                what, note = word, note.removeprefix(sign).lstrip(": ")
    return {
        "product": row.product.name,
        "what": what,
        "other": row.via_product.name if row.via_product_id else "",
        "supplier": sellers.get(row.lot_id, "") if row.reason == "purchase" else "",
        "delta": row.delta.normalize(),
        "is_in": row.delta > 0,
        "unit": "pz" if row.product.stock_unit == "piece" else "kg",
        "note": note,
        "at": row.created_at,
        "cost": costs.get(row.lot_id) if row.reason == "purchase" else None,
    }


def _costs(rows):
    """What each lot cost and leaves, by lot. Empty when the store does not answer."""
    if not any(row.lot_id and row.reason == "purchase" for row in rows):
        return {}
    try:
        lots = services.get_gateway().recent_purchases(limit=LOTS_READ)
    except (services.GatewayError, services.GatewayUnavailable):
        return {}
    return {lot["lot_id"]: lot for lot in lots}


def history(query):
    """Every movement of the stock, from the newest to the first, fifty by page."""
    kind = query.get("tipo", "")
    kind = kind if kind in KINDS else ""
    text = search_text(query.get("q", ""))
    found = StockMovement.objects.select_related("product", "via_product").filter(KINDS[kind][1])
    if text:
        bought_from = PurchaseLot.objects.filter(carries("supplier__name", text)).values("pk")
        found = found.filter(Q(carries("product__name", text)) | Q(lot_id__in=bought_from))
    page = Paginator(found.order_by("-created_at", "-pk"), HISTORY_PAGE).get_page(
        query.get("pagina")
    )

    def at(number):
        return address("historial", tipo=kind, q=text, pagina=number)

    rows = list(page)
    costs, sellers = _costs(rows), _sellers(rows)
    return {
        "movements": [_movement(row, costs, sellers) for row in rows],
        "page": page,
        "newer": at(page.previous_page_number()) if page.has_previous() else "",
        "older": at(page.next_page_number()) if page.has_next() else "",
        "kind": kind,
        "query": text,
        "kinds": [
            {"label": label, "url": address("historial", tipo=key, q=text), "active": key == kind}
            for key, (label, _) in KINDS.items()
        ],
    }
