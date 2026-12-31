"""The public catalogue (ventas:catalogo, /productos/) and the page of each product.

The catalogue is the store's products.html in Django; its old address answers with a 301, so
links, bookmarks and the service worker of the PWA land on the new page. Each card opens the page
of its product, where the customer configures the order the way the CodePen dPGYMxJ asked for
(Engram #541): by weight, by money or by pieces, the thickness of the cut and free notes. The
live summary asks the one quote of the server (`checkout_total.quote_order`, the same that totals
the cart and the charge) for the number; the browser never computes a price.
"""

from decimal import Decimal
from math import ceil
from types import SimpleNamespace

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import cache_control, never_cache
from django.views.decorators.http import require_safe
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.utils.urls import remove_query_param

from api.paginacion import Charolas, same_address
from inventory import packages
from inventory.models import store_image_url
from ventas import catalog, checkout_total, domain, services, throttle
from ventas.forms import CartLineForm
from ventas.lectores import con_pase
from ventas.views.carrito import line_data
from ventas.views.comun import chosen_currency, currency_of, modes_of, moved_to, searched

# One template with two modes: the catalogue when the context has no `product`, the page of a
# product when it has one.
PRODUCTS_TEMPLATE = "ventas/productos.html"
CATALOG_PER_PAGE = 12
SEARCH_RESULTS = 8
SEARCH_MIN_LENGTH = 2
# The order the configuration lists the ways of selling, the one of the CodePen.
MODE_ORDER = ("weight", "money", "pieces")
# The thickness slider when the panel gave no range: the one of the CodePen.
THICKNESS_DEFAULTS = {"min": Decimal("0.50"), "max": Decimal("3.00"), "default": Decimal("1.25")}
THICKNESS_STEP = "0.25"
# Live quotes and searches per client address and minute: a person typing never reaches them, a
# script does.
QUOTES_PER_MINUTE = 90
SEARCHES_PER_MINUTE = 120

products_html = moved_to("ventas:catalogo")


class Charola(list):
    """The products of one tray of the catalogue, with what the page says around them."""

    def __init__(self, products, charolas, size, inicio):
        super().__init__(products)
        total = charolas.total
        self.paginator = SimpleNamespace(count=total, num_pages=max(1, ceil(total / size)))
        self.vistos = charolas.seen()
        self.inicio = inicio
        self.anterior = charolas.get_previous_link()
        self.siguiente = charolas.get_next_link()
        self.mas_desde = same_address("api:producto-list", self.siguiente)


def _start_of(number, size, total):
    """Where an address of the old numbered pages (`?page=2`) begins, never past the end."""
    last = max(0, total - 1) // size * size
    if number and number.isdecimal():
        # Longer than the last start is past the end, however long it is.
        return last if len(number) > 9 else min(max(0, int(number) - 1) * size, last)
    return 0


def _too_fast(request):
    """The answer for an address that opens pages like a program; None for everybody else."""
    if not throttle.too_many(request, "paginas", settings.STORE_PAGES_PER_MINUTE) or con_pase(
        request
    ):
        return None
    return HttpResponse(
        "Abriste muchas páginas seguidas. Espera un minuto y vuelve a intentar.",
        status=429,
        headers={"Retry-After": "60"},
        content_type="text/plain; charset=utf-8",
    )


def catalogue_context(request):
    """What the catalogue page shows for this address; NotFound for a cursor that is broken."""
    products, context = searched(request)
    size = CATALOG_PER_PAGE
    charolas = Charolas()
    start = _start_of(request.GET.get("page"), size, products.count())
    tray = charolas.paginate_queryset(
        products, Request(request), size=size, address=request.get_full_path(), start=start
    )
    inicio = remove_query_param(remove_query_param(request.get_full_path(), "despues"), "page")
    return {"page_obj": Charola(tray, charolas, size, inicio), **context}


@require_safe
def catalogo(request):
    """The public catalogue: each card opens the configuration of its product. Reads only."""
    if refused := _too_fast(request):
        return refused
    try:
        context = catalogue_context(request)
    except NotFound:
        context = None
    # A broken cursor, or one that stands past the last product: back to the start of the search.
    if context is None or (not context["page_obj"] and context["page_obj"].paginator.count):
        return redirect(remove_query_param(request.get_full_path(), "despues"))
    return render(request, PRODUCTS_TEMPLATE, context)


def _thickness(product):
    spec = catalog.spec_of(product)

    def pick(field, key):
        value = getattr(spec, field, None) if spec is not None else None
        return value if value else THICKNESS_DEFAULTS[key]

    low, high = pick("thickness_min_in", "min"), pick("thickness_max_in", "max")
    marks, mark = [], low
    while mark <= high:
        marks.append(mark)
        mark += Decimal("0.5")
    return {
        "min": low,
        "max": high,
        "default": pick("thickness_default_in", "default"),
        "step": THICKNESS_STEP,
        "marcas": marks,
    }


@require_safe
def producto(request, pk):
    """The page of a product with its configuration (ventas:producto, /productos/<id>/)."""
    if refused := _too_fast(request):
        return refused
    product = get_object_or_404(catalog.active_products(), pk=pk)
    metadata = product.metadata if isinstance(product.metadata, dict) else {}
    extra = metadata.get("galeria", [])
    photos = [product.image_src]
    if isinstance(extra, list):
        photos.extend(store_image_url(item) for item in extra if isinstance(item, str))
    available_photos = list(dict.fromkeys(photo for photo in photos if photo))[:3]
    # TEMPORARY: until real shots exist, a cut with fewer than three photos repeats its first one
    # to fill the three-frame layout (Eduardo L11). No image is generated and no angle is invented.
    gallery = available_photos + available_photos[:1] * (3 - len(available_photos))
    modes = dict(modes_of(product))
    context = {
        "product": product,
        "contents": packages.contents(product),
        "photos": gallery,
        "distinct_photo_count": len(available_photos),
        "sku": metadata.get("sku") or f"CR-{product.pk}",
        "modes": [(mode, modes[mode]) for mode in MODE_ORDER if mode in modes],
        "currency": chosen_currency(request),
        "currencies": list(domain.CURRENCY_LABELS.items()),
        "units": domain.UNITS,
        "asks_thickness": catalog.asks_thickness(product),
        "thickness": _thickness(product),
        "relacionados": catalog.active_products()
        .filter(category=product.category)
        .exclude(pk=product.pk)[:4],
    }
    return render(request, PRODUCTS_TEMPLATE, context)


@never_cache
@require_safe
def cotizar(request, pk):
    """The live summary of the configuration: what the store charges for that one line, as JSON.

    It changes nothing (no cart, no order) and is never cached: prices and the exchange rate move.
    The limit per client is checked before anything is read. A line the form refuses, or the
    store refuses, is a 400 with the reason in words; a product that is not sold is a 404 in
    JSON too, so the script reads one shape; without the store, a 503.

    `currency` (MXN, or USD to read a money amount as dollars) is the currency the amount was typed
    in; dollars become pesos at the panel's house rate (rule 6). The answer carries the dollars when
    the store has a valid rate, and the warnings as sentences.
    """
    if throttle.too_many(request, "cotizar", QUOTES_PER_MINUTE):
        return JsonResponse({"error": domain.TOO_MANY_REQUESTS_MESSAGE}, status=429)
    product = catalog.active_products().filter(pk=pk).first()
    if product is None:
        return JsonResponse({"error": domain.ERROR_MESSAGES["product_not_found"]}, status=404)
    form = CartLineForm(line_data(request.GET))
    if not form.is_valid():
        error = next(iter(form.errors.values()))[0]
        return JsonResponse({"error": error}, status=400)
    currency = currency_of(request.GET.get("currency"))
    line = form.line_for(product.pk, amount_currency=currency)
    try:
        quote = checkout_total.quote_order(
            [checkout_total.from_session_line(line)], currency=currency
        )
        quoted = checkout_total.as_store_quote(quote).lines[0]
        rate = quote.house_rate or checkout_total.house_rate_or_none()
    except checkout_total.QuoteRefused as refusal:
        return JsonResponse({"error": refusal.message}, status=400)
    except services.GatewayUnavailable:
        return JsonResponse({"error": domain.UNAVAILABLE_MESSAGE}, status=503)
    return JsonResponse(
        {
            "total": f"{quoted.line_total_mxn:.2f}",
            "descuento": f"{quoted.discount_mxn:.2f}",
            "kg": f"{quoted.quantity_kg:.3f}",
            "piezas": quoted.pieces,
            "moneda": currency,
            "total_usd": None
            if rate is None
            else f"{checkout_total.usd_total(quoted.line_total_mxn, rate):.2f}",
            "avisos": [domain.WARNING_MESSAGES.get(code, code) for code in quoted.warnings],
        }
    )


@cache_control(private=True, max_age=30)
@require_safe
def buscar(request):
    """The live search of the header: up to eight active products whose name matches, as JSON.

    The search form itself is a plain GET to the catalogue, so this only speeds it up. Limited
    per client; the browser may keep an answer for 30 seconds, no shared cache may.
    """
    if throttle.too_many(request, "buscar", SEARCHES_PER_MINUTE):
        return JsonResponse({"resultados": [], "error": "Demasiadas búsquedas."}, status=429)
    query = catalog.clean_query(request.GET.get("q", "")).strip()
    if not query and request.GET.get("seccion") == "nuevo":
        products = catalog.active_products().order_by("-created_at", "-pk")
    elif len(query) < SEARCH_MIN_LENGTH:
        return JsonResponse({"resultados": []})
    else:
        products, _ = catalog.filtered(
            catalog.active_products(), query[: catalog.SEARCH_MAX_LENGTH], ""
        )
    return JsonResponse(
        {
            "resultados": [
                {
                    "nombre": product.name,
                    "url": reverse("ventas:producto", args=[product.pk]),
                    "precio": f"{product.current_price:.2f}",
                    "unidad": product.unit_label,
                    "imagen": product.image_src,
                }
                for product in products[:SEARCH_RESULTS]
            ]
        }
    )
