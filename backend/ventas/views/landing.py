"""The store's landing page: the real index.html, painted by Django (ventas:landing, /).

The template (ventas/index.html) keeps the design, the texts and the sections of index.html. The
two parts that were React islands reading Supabase from the browser are painted here instead, from
the real catalogue (`ventas.catalog`): the nine category tiles and the showcase, where the admin
chooses in the panel what goes first (`inventory.packages.picks`). Nothing private
reaches the template (no cost, no inactive product). The reviews stay an island of the page, as
index.html mounts them, because their texts live in src/data/resenas.ts. The FAQ is the only
section index.html did not have: the menus and the footers of the other pages link to it.
"""

from django.shortcuts import render
from django.views.decorators.http import require_safe

from inventory import packages
from inventory.models import Category, LandingPick, store_image_url
from ventas import catalog
from ventas.models import StoreSettings
from ventas.views.comun import moved_to

index_html = moved_to("ventas:landing")

# What the database does not carry, per category: the icon and the line of its tile. The lines
# are the texts of src/components/CategoryCard/CategoryCard.tsx, kept word for word (keyed by
# slug, which survives a rename of the category in the panel). The icon is the name of a symbol
# of the site's sprite (parciales/_iconos.html, drawn as `#i-<name>`): one icon library per page.
CATEGORY_PRESENTATION = {
    "carnes-rojas": ("flame", "Selección premium para parrilla y asados"),
    "cortes-especiales": ("star", "Cortes exclusivos y gourmet"),
    "cerdo": ("pig", "Chuletas, costillas y carnitas"),
    "pollo": ("drumstick", "Fresco del día, en todas sus piezas"),
    "embutidos": ("sausage", "Salchichas, longaniza y tocino"),
    "preparadas": ("basket", "Chorizos y carnes ya sazonadas"),
    "ofertas": ("tag", "Paquetes y precios de temporada"),
    "merch": ("bag", "Gorras, cuchillos y accesorios"),
    "otros": ("box", "Carbón, hielo y lo que falte para el asador"),
}
FALLBACK_PRESENTATION = ("shop", "Productos de la carnicería")
FALLBACK_PHOTO = "/img/products/otrosproductos.webp"

# The showcase of src/components/Showcase/Showcase.tsx: a carousel of three products and four cards
# under it. What the admin picked in the panel goes first (`inventory.packages.picks`); the places
# left are filled with the cuts sold by weight of these categories, the dearest first: merch
# carries a price per piece in the same column and `ofertas` are whole packages.
SELLABLE_BY_WEIGHT = frozenset({"cortes-especiales", "carnes-rojas", "cerdo", "pollo"})
SLIDE_COUNT = packages.SECTION_LIMITS[LandingPick.Section.CAROUSEL]
CARD_COUNT = packages.SECTION_LIMITS[LandingPick.Section.POPULAR]

# The three questions the business can answer today. Two more of the design (weight policy and
# payment) are not published until the butcher shop validates them: an answer it cannot keep is
# worse than no question. The answer about the minimum is written from `store_settings` (see
# `minimum_answer`), the row every order is checked against, so the page never promises another.
MINIMUM_QUESTION = "¿Cuál es el pedido mínimo?"
FAQ = (
    (
        "¿A qué zonas entregan?",
        "A zonas participantes de San Luis Potosí. Escríbenos o llámanos con tu colonia y te "
        "confirmamos si llegamos.",
    ),
    (
        "¿Puedo pedir por precio en vez de por peso?",
        "Sí. En cada corte eliges por peso, por precio o por pieza, y el grosor que quieres.",
    ),
)


def _bento(categorias):
    """The tiles of the bento: every active category, in its order, with its icon and its photo.

    `posicion` is the tile's number in the grid (`category-card-N` in css/pages/_bento-main.scss).
    It comes from the order column, so reordering the categories in the panel moves the tile. A
    zero (the column's default) means "not placed yet": the tile takes its position in the list.
    """
    tiles = []
    for index, categoria in enumerate(categorias, start=1):
        icono, descripcion = CATEGORY_PRESENTATION.get(categoria.slug, FALLBACK_PRESENTATION)
        tiles.append(
            {
                "categoria": categoria,
                "posicion": categoria.order or index,
                "icono": icono,
                "descripcion": descripcion,
                "foto": store_image_url(categoria.image_url) or FALLBACK_PHOTO,
            }
        )
    return tiles


def _showcase():
    """The slides, the cards and what is new: the admin's picks first, then the dearest cuts.

    A cut that was picked for a section never fills a place of another one by itself. «Lo nuevo»
    has no automatic rule: it holds the picks and nothing else.
    """
    picked = {
        section: [product for product in packages.picks(section) if product.image_src]
        for section in LandingPick.Section
    }
    chosen = {product.pk for products in picked.values() for product in products}
    dearest = sorted(
        (
            product
            for product in catalog.active_products()
            if product.image_src
            and product.unit_label == "kg"
            and product.category.slug in SELLABLE_BY_WEIGHT
            and product.pk not in chosen
        ),
        key=lambda product: product.price_per_kg,
        reverse=True,
    )
    slides = picked[LandingPick.Section.CAROUSEL]
    free = max(SLIDE_COUNT - len(slides), 0)
    cards = picked[LandingPick.Section.POPULAR] + dearest[free:]
    return slides + dearest[:free], cards[:CARD_COUNT], picked[LandingPick.Section.NEW]


def _pesos(amount):
    """$1,150 for a whole amount, $199.50 otherwise."""
    return f"${amount:,.0f}" if amount == amount.to_integral_value() else f"${amount:,.2f}"


def minimum_answer(settings=None):
    """The FAQ answer about the minimum order, from the minimums the store enforces."""
    settings = settings or StoreSettings.current()
    door = settings.min_order_delivery
    counter = settings.min_order_pickup
    delivery = (
        "Para entrega a domicilio no hay mínimo."
        if door <= 0
        else f"Para entrega a domicilio, {_pesos(door)}."
    )
    pickup = (
        "Si pasas a recoger a la tienda no hay mínimo."
        if counter <= 0
        else f"Si pasas a recoger a la tienda, {_pesos(counter)}."
    )
    return f"{delivery} {pickup}"


def faq():
    return ((MINIMUM_QUESTION, minimum_answer()), *FAQ)


@require_safe
def landing(request):
    """The landing page of the store."""
    diapositivas, fichas, novedades = _showcase()
    context = {
        "bento": _bento(Category.objects.filter(is_active=True).order_by("order", "name")),
        "diapositivas": diapositivas,
        "fichas": fichas,
        "novedades": novedades,
        "preguntas": faq(),
        "ofertas": catalog.running_offers(),
    }
    return render(request, "ventas/index.html", context)


@require_safe
def privacidad(request):
    """The privacy notice of the store (ventas:privacidad, /privacidad/): static text, no data."""
    return render(request, "ventas/tienda/privacidad.html")
