"""What the pages of `ventas` share: the product listing, the quote of a cart and the 301s.

The store (productos, carrito) and the counter sale of the panel (mostrador) list the same
catalogue and quote with the one quote of the server (`checkout_total.quote_order`), so the steps
live here once.
"""

from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpResponsePermanentRedirect
from django.urls import reverse
from django.utils import timezone
from django.utils.timesince import timesince
from django.views.decorators.http import require_safe

from inventory.models import Category, amount_text
from ventas import catalog, checkout_total, domain, services
from ventas.filtros import PriceFilter

# What a card says of an order before «y 2 más».
SHOWN_ITEMS = 3


def _quantity(text):
    try:
        return format(Decimal(str(text)).normalize(), "f")
    except (InvalidOperation, ValueError):
        return str(text)


def items_summary(lines):
    """ "1.5 kg Arrachera, 2 pz Chorizo y 1 más": the first lines of the order, in words."""
    parts = []
    for line in lines or []:
        name = (line.get("product_name") or "").strip()
        if not name:
            continue
        if line.get("components"):  # a package: «2 de Paquete Uno»
            parts.append(f"{line.get('pieces') or 1} de {name}")
        elif line.get("pieces"):
            parts.append(f"{line['pieces']} pz {name}")
        elif line.get("quantity_kg"):
            parts.append(f"{_quantity(line['quantity_kg'])} kg {name}")
        else:
            parts.append(name)
    shown = ", ".join(parts[:SHOWN_ITEMS])
    extra = len(parts) - SHOWN_ITEMS
    return f"{shown} y {extra} más" if extra > 0 else shown


def page_of(request, products, per_page):
    return Paginator(products, per_page).get_page(request.GET.get("page"))


def searched(request):
    """The store's products as the address narrows them, and what the catalogue shows with them."""
    products, query, category_id = catalog.from_address(catalog.active_products(), request.GET)
    precio = PriceFilter.from_address(request.GET)
    return products, {
        "categories": Category.objects.filter(is_active=True).order_by("order", "name"),
        "query": query,
        "selected_category": category_id,
        "precio": precio,
        # What each link of the page keeps when it changes one thing.
        "sin_categoria": precio.address(q=query),
        "sin_busqueda": precio.address(category=category_id),
        "sin_precio": precio.address(with_range=False, q=query, category=category_id),
    }


def listing(request, per_page):
    products, context = searched(request)
    return {"page_obj": page_of(request, products, per_page), **context}


def moved_to(name):
    """A view for an old static address of the store: a 301 to its Django page, query kept."""

    @require_safe
    def view(request):
        target = reverse(name)
        if request.GET:
            target = f"{target}?{request.GET.urlencode()}"
        return HttpResponsePermanentRedirect(target)

    view.__name__ = f"moved_to_{name.replace(':', '_')}"
    return view


def _quote(lines, currency):
    """The one quote of the server (`checkout_total.quote_order`), drawn as `services.Quote`."""
    items = [checkout_total.from_session_line(line) for line in lines]
    return checkout_total.as_store_quote(checkout_total.quote_order(items, currency=currency))


def _store_quote_lines(lines, currency):
    rows, blocked = [], False
    for line in lines:
        try:
            rows.append({"line": line, "quote": _quote([line], currency).lines[0]})
        except checkout_total.QuoteRefused as refusal:
            rows.append({"line": line, "error": refusal.message})
            blocked = True
    return rows, blocked


def store_quote_rows(request, lines, currency):
    """The public cart and the counter sale: the one quote of the server, the same that totals
    the payment (and that prices a pound like `create_order_staff`, 0.45359237 kg).

    Each money line is read in the currency it was typed in and converted with the panel's house
    rate (rule 6); the cart's currency only says how the total is shown and charged.
    Return (rows, quote or None, currency used, blocked).
    """
    if not lines:
        return [], None, currency, True
    try:
        try:
            quote = _quote(lines, currency)
        except checkout_total.QuoteRefused as refusal:
            if refusal.code == "fx_unavailable" and currency == "USD":
                messages.warning(request, domain.ERROR_MESSAGES["fx_unavailable"])
                currency = domain.DEFAULT_CURRENCY
                quote = _quote(lines, currency)
            else:
                raise
    except checkout_total.QuoteRefused:
        rows, _ = _store_quote_lines(lines, currency)
        return rows, None, currency, True
    except services.GatewayUnavailable:
        messages.error(request, domain.UNAVAILABLE_MESSAGE)
        return [{"line": line} for line in lines], None, currency, True
    rows = [
        {"line": line, "quote": quoted} for line, quoted in zip(lines, quote.lines, strict=True)
    ]
    return rows, quote, currency, False


def modes_of(product):
    labels = domain.MODE_LABELS
    if product.unit_label == "paquete":
        labels = {**labels, "pieces": "Por paquete"}
    return [(mode, labels[mode]) for mode in catalog.sale_modes(product)]


def currency_of(value):
    return value if value in domain.CURRENCY_LABELS else domain.DEFAULT_CURRENCY


# The currency the customer last picked, on the sheet or in the cart. A money line keeps its own
# currency (`amount_currency`); this only says how the cart shows its total.
CURRENCY_SESSION_KEY = "tienda_currency"


def chosen_currency(request, value=None):
    """`value` when it is a currency of the store (and remember it); else the one remembered."""
    if value in domain.CURRENCY_LABELS:
        request.session[CURRENCY_SESSION_KEY] = value
        return value
    return currency_of(request.session.get(CURRENCY_SESSION_KEY))


def wants_json(request):
    """True when the client asks for JSON (`Accept: application/json`), as a script does.

    A form of the page sends the `Accept` of a browser, so it keeps the redirect and the message
    it always had; only a script that names JSON gets JSON.
    """
    return "application/json" in request.headers.get("Accept", "")


def stage_start(order):
    """When the order entered its current stage: `ready_at` if it is ready, else its last change.

    None when neither is known. `with_labels` and the averages of the board read the stage here.
    """
    return (order.ready_at if order.status == "ready" else None) or order.updated_at


def with_labels(order):
    order.status_label = domain.status_label(order.status, order.delivery_type)
    order.delivery_label = domain.DELIVERY_LABELS.get(order.delivery_type, order.delivery_type)
    order.is_delivery = order.delivery_type == "delivery"
    # The numbers start at 1 every day, so two open orders can share one: the order that is not of
    # today says its day. None for today.
    day = timezone.localtime(order.created_at).date()
    order.folio_day = None if day == timezone.localdate() else day
    # Orders are born paid: the time since created_at, in its largest unit ("5 horas", "1 día").
    order.paid_ago = timesince(order.created_at, depth=1)
    # How long it has been in its stage, in one unit too ("1 día", not "1 día, 1 hora"): a ready
    # order counts from `ready_at`, any other from its last change. Empty when neither is known.
    start = stage_start(order)
    order.stage_ago = timesince(start, depth=1) if start else ""
    order.channel_label = domain.CHANNEL_LABELS.get(order.channel, order.channel)
    order.moves = [
        (to, domain.move_label(to, order.delivery_type))
        for to in domain.allowed_moves(order.status, order.delivery_type)
    ]
    return order


def with_contents(order):
    """Give each package line of the order `contents`: what it brings, for the whole line.

    The order keeps the amounts of one package (`components`, the copy the store took when the
    order was born). Whoever prepares it needs the total, so the amounts are multiplied here by the
    packages of the line. A line that is not a package gets an empty list.
    """
    for line in order.lines:
        packages = line.get("pieces") or 1
        line["contents"] = [
            {
                "name": part["name"],
                "amount": amount_text(Decimal(str(part["amount"])) * packages, part["unit"]),
                "detail": part.get("detail", ""),
            }
            for part in line.get("components") or ()
        ]
    return order


class BodyRefused(Exception):
    """A JSON body that is too large (413) or is not a JSON object (400)."""

    def __init__(self, status):
        super().__init__(status)
        self.status = status


def json_body(request, limit):
    """The JSON object of a request, read only when its size is within `limit` bytes."""
    import json

    declared = request.META.get("CONTENT_LENGTH") or "0"
    if not declared.isdecimal() or int(declared) > limit or len(request.body) > limit:
        raise BodyRefused(413)
    try:
        data = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError):
        raise BodyRefused(400) from None
    if not isinstance(data, dict):
        raise BodyRefused(400)
    return data
