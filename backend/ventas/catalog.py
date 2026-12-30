"""What the sales pages know about a product before asking the store: how it can be sold.

The one quote of the server decides the price and refuses a way of selling that is not allowed
(`checkout_total.quote_order`). This module only decides which choices a form offers, so nobody is
offered a choice that would be refused: a product priced per piece or package is sold by pieces; a
product priced per kilo by money and by weight, and also by pieces when the owner turned "Se vende
por pieza" on in the panel (`products.sale_modes` lists it) and its cut spec says what a piece
weighs. The thickness is only asked for when the spec has a default thickness to compare it with.
"""

from django.db.models import Case, Q, Value, When

from inventory.models import CutSpec, Product, Promotion
from inventory.search import carries
from ventas.filtros import PriceFilter

MODES = ("money", "weight", "pieces")
# What the public pages accept from the address bar. A search longer than this is cut, and a
# category id of more than nine digits may not fit the integer of the database: both are input
# nobody types, so they are shaped here instead of reaching the database as a 500.
SEARCH_MAX_LENGTH = 80
CATEGORY_ID_MAX_DIGITS = 9


def spec_of(product):
    """Return the cut spec of a product, or None."""
    try:
        return product.spec
    except CutSpec.DoesNotExist:
        return None


def sale_modes(product):
    """Return the ways the product can be sold, in the order the forms list them."""
    if product.unit_label != "kg":
        return ["pieces"]
    spec = spec_of(product)
    modes = ["money", "weight"]
    if "pieces" in (product.sale_modes or []) and spec is not None and spec.avg_piece_weight_kg:
        modes.append("pieces")
    return modes


def asks_thickness(product):
    spec = spec_of(product)
    return "pieces" in sale_modes(product) and spec is not None and bool(spec.thickness_default_in)


def active_products():
    """The products the store sells now: active, in an active category.

    Each one knows its price of today (`Product.current_price`): one more query for the whole list.
    A package comes with what it brings (`inventory.packages`): one more when there is a package in
    it, and none when there is not.
    """
    return (
        Product.objects.filter(is_active=True, category__is_active=True)
        .select_related("category", "spec", "package")
        .prefetch_related("package__items", Promotion.of_today())
        .order_by("name", "pk")
    )


def clean_query(text):
    """The search text without NUL bytes (Postgres refuses them in a text parameter, F-22)."""
    return text.replace("\x00", "")


def search_text(raw):
    """What somebody typed to search: clean, with no spaces around and cut to a search."""
    return clean_query(raw).strip()[:SEARCH_MAX_LENGTH]


def category_digits(raw):
    """The id of a category as plain digits, or "" when it cannot be one.

    isdecimal(), not isdigit(): "²" passes isdigit() but int("²") raises. PostgreSQL refuses a
    number longer than its column.
    """
    raw = raw.strip()
    fits = raw.isdecimal() and len(raw) <= CATEGORY_ID_MAX_DIGITS
    return str(int(raw)) if fits else ""


def from_address(products, params):
    """Narrow `products` by what an address asks for: (products, query, category id).

    It reads `q`, `category` and the price range and order of `ventas.filtros`.
    """
    query = search_text(params.get("q", ""))
    products, category_id = filtered(products, query, params.get("category", ""))
    return PriceFilter.from_address(params).apply(products), query, category_id


def filtered(products, query, category_id):
    """Narrow `products` by free text (name or description, accents aside) and by category.

    With a text, the products that carry it in their name go first: «rib» finds Rib Eye before a
    package that only mentions it.
    Return the queryset and the category id that was applied, as plain digits ("" when there is
    none, or it is not a number, or it has more digits than an id can).
    """
    if query:
        in_name = Q(carries("name", query))
        # Named so that a cursor can stand on it (api.paginacion).
        rank = Case(When(in_name, then=Value(0)), default=Value(1))
        products = (
            products.filter(in_name | Q(carries("description", query)))
            .annotate(name_rank=rank)
            .order_by("name_rank", "name", "pk")
        )
    category = category_digits(category_id)
    if category:
        products = products.filter(category_id=int(category))
    return products, category


OFFER_COUNT = 4
OFFERS_CATEGORY = "ofertas"


def running_offers():
    """The offers block of the landing, from the real catalogue.

    An offer is an active product of an active category with a promotion running now
    (`starts_at <= now < ends_at`, the window `quote_cart` charges), at the price the promotion
    leaves. With no promotion running it falls back to the active products of the `ofertas`
    category at their list price, so the section never invents a discount. Each offer is
    `{producto, precio, antes, hasta}`; `antes` and `hasta` are None for the fallback.
    """
    running = (
        Promotion.running()
        .filter(product__is_active=True, product__category__is_active=True)
        .select_related("product", "product__category")
        .order_by("ends_at", "pk")
    )
    offers, seen = [], set()
    for promotion in running:
        product = promotion.product
        if product.pk in seen:
            continue
        seen.add(product.pk)
        offers.append(
            {
                "producto": product,
                "precio": promotion.price_for(product.price_per_kg),
                "antes": product.price_per_kg,
                "hasta": promotion.ends_at,
            }
        )
        if len(offers) == OFFER_COUNT:
            break
    if offers:
        return offers
    packages = active_products().filter(category__slug=OFFERS_CATEGORY)[:OFFER_COUNT]
    return [
        {"producto": product, "precio": product.price_per_kg, "antes": None, "hasta": None}
        for product in packages
    ]
