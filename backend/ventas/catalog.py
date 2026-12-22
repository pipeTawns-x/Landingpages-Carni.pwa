"""What the sales pages know about a product before asking the store: how it can be sold.

The store decides the price and refuses a way of selling it does not allow (`quote_line`). This
module only decides which choices a form offers, so nobody is offered a choice the store would
refuse: a product priced per piece or package is sold by pieces; a product priced per kilo by
money and by weight, and also by pieces when the owner turned "Se vende por pieza" on in the
panel (`products.sale_modes` lists it) and its cut spec says what a piece weighs. The thickness
is only asked for when the spec has a default thickness to compare it with.
"""

from django.db.models import Q

from inventory.models import CutSpec, Product

MODES = ("money", "weight", "pieces")
# What the public pages accept from the address bar. A search longer than this is cut, and a
# category id longer than the digits of a 32-bit integer cannot name a category: both are input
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

    A package comes with what it brings (`inventory.packages`): one more query for the whole list
    when there is a package in it, and none when there is not.
    """
    return (
        Product.objects.filter(is_active=True, category__is_active=True)
        .select_related("category", "spec", "package")
        .prefetch_related("package__items")
        .order_by("name", "pk")
    )


def clean_query(text):
    """The search text without NUL bytes (Postgres refuses them in a text parameter, F-22)."""
    return text.replace("\x00", "")


def filtered(products, query, category_id):
    """Narrow `products` by free text (name or description) and by category.

    Return the queryset and the category id that was applied, as plain digits ("" when there is
    none, or it is not a number, or it has more digits than an id can).
    """
    if query:
        products = products.filter(Q(name__icontains=query) | Q(description__icontains=query))
    if category_id.isdecimal() and len(category_id) <= CATEGORY_ID_MAX_DIGITS:
        category = int(category_id)
        return products.filter(category_id=category), str(category)
    return products, ""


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
    from django.utils import timezone

    from inventory.models import Promotion

    now = timezone.now()
    running = (
        Promotion.objects.filter(
            is_active=True,
            starts_at__lte=now,
            ends_at__gt=now,
            product__is_active=True,
            product__category__is_active=True,
        )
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
