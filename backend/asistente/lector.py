"""The reader of our own store: its public pages, and nothing else.

It opens the list of products, follows each card to the sheet of the product and the "next page"
link until there is none, and reads the name, price, unit, stock and description with the
selectors below. The address is `settings.STORE_ORIGIN` and only that: it never comes from a
parameter, and a jump or a link to another site stops the reading.
"""

import datetime
import http.client
import logging
import re
import time
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation
from urllib.parse import urljoin, urlsplit

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from asistente.models import Lectura, ProductoLeido
from asistente.selectores import parse
from ventas import lectores

logger = logging.getLogger(__name__)

# Where the reading starts.
LIST_PATH = "/productos/"
# The list (ventas/templates/ventas/parciales/_catalogo.html and _tarjeta_producto.html).
LIST_CARD_LINKS = "ul[data-product-grid] a.tw-card-shell__enlace"
LIST_GRID = "ul[data-product-grid]"
LIST_NEXT_PAGE = "a[data-more-products]"
# The sheet of one product (ventas/templates/ventas/parciales/_ficha.html).
SHEET_NAME = "section[data-ficha] h1.ficha__titulo"
SHEET_PRICE = "section[data-ficha] p.ficha__precio"
SHEET_UNIT = "section[data-ficha] p.ficha__precio span.ficha__unidad"
SHEET_STOCK = "section[data-ficha] p.ficha__stock span.ficha__existencias"
SHEET_DESCRIPTION = "section[data-ficha] p.ficha__descripcion"

SHEET_ADDRESS = re.compile(r"^/productos/(\d{1,18})/$")

MAX_PAGES = 300
# What `ProductoLeido.precio` holds: ten digits, two of them cents.
MAX_PRICE = Decimal("100000000")
MAX_BYTES = 2 * 1024 * 1024
TIMEOUT_SECONDS = 10
PAUSE_SECONDS = 0.1
# A reading older than this and still "in progress" died without saying so (a killed process).
STALE_AFTER = datetime.timedelta(hours=1)


class ReadingFailed(Exception):
    """The reading did not finish; the message says why, in words for the terminal."""


def _origin(url):
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc.lower())


def _ours(url):
    """`url` when it is a page of our own store; otherwise the reading stops."""
    if _origin(url) != _origin(settings.STORE_ORIGIN):
        raise ReadingFailed("Una página mandó a otro sitio y no la seguí.")
    return url


class _SameSiteOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        _ours(urljoin(request.full_url, newurl))
        return super().redirect_request(request, fp, code, msg, headers, newurl)


class _Visit:
    """The pages of one reading: counted, limited and with a short pause between them."""

    def __init__(self):
        # No proxy of the environment: the store is asked directly.
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SameSiteOnly())
        self.headers = {
            "User-Agent": "carni-lector",
            "Accept": "text/html",
            lectores.HEADER: lectores.pase(),
        }
        self.pages = 0

    def get(self, url):
        if self.pages >= MAX_PAGES:
            raise ReadingFailed(f"La tienda pasa de {MAX_PAGES} páginas; no terminé.")
        if self.pages:
            time.sleep(PAUSE_SECONDS)
        self.pages += 1
        path = urlsplit(url).path
        request = urllib.request.Request(_ours(url), headers=self.headers)
        try:
            with self.opener.open(request, timeout=TIMEOUT_SECONDS) as response:
                body = response.read(MAX_BYTES + 1)
        except urllib.error.HTTPError as error:
            raise ReadingFailed(f"{path} contestó {error.code}.") from None
        except (OSError, http.client.HTTPException) as error:
            raise ReadingFailed(f"No pude leer {path}: {type(error).__name__}.") from None
        if len(body) > MAX_BYTES:
            raise ReadingFailed(f"{path} pesa más de lo que leo.")
        return parse(body.decode("utf-8", errors="replace"))


def _sheet_links(visit):
    """The address of every sheet, following the next page link of the list."""
    url = settings.STORE_ORIGIN + LIST_PATH
    seen_pages, sheets, announced = set(), {}, None
    while url and url not in seen_pages:
        seen_pages.add(url)
        page = visit.get(url)
        grid = page.first(LIST_GRID)
        if announced is None and grid is not None:
            total = grid.attrs.get("data-total", "")
            announced = int(total) if total.isdecimal() else None
        for link in page.select(LIST_CARD_LINKS):
            sheets[_ours(urljoin(url, link.attrs.get("href", "")))] = None
        next_link = page.first(LIST_NEXT_PAGE)
        url = urljoin(url, next_link.attrs["href"]) if next_link is not None else None
    if not sheets:
        raise ReadingFailed("No encontré productos en la lista.")
    if announced is not None and len(sheets) < announced:
        raise ReadingFailed(f"La lista dice {announced} productos y solo encontré {len(sheets)}.")
    return list(sheets)


def _product(page, url):
    path = urlsplit(url).path
    number = SHEET_ADDRESS.match(path)
    name, price = page.first(SHEET_NAME), page.first(SHEET_PRICE)
    if number is None or name is None or price is None or not name.text():
        raise ReadingFailed(f"{path} no tiene la ficha que esperaba.")
    try:
        amount = Decimal(price.own_text().replace("$", "").replace(",", "").strip())
    except InvalidOperation:
        amount = Decimal("NaN")
    if not (amount.is_finite() and 0 < amount < MAX_PRICE):
        raise ReadingFailed(f"{path} no dice un precio que entienda.")

    def said(selector):
        node = page.first(selector)
        return node.text() if node is not None else ""

    return ProductoLeido(
        producto_id=int(number.group(1)),
        nombre=name.text()[:200],
        precio=amount,
        unidad=said(SHEET_UNIT).lstrip("/ ")[:20],
        existencia=said(SHEET_STOCK)[:80],
        descripcion=said(SHEET_DESCRIPTION),
        direccion=path,
    )


def _start():
    """The row of this reading; refused while another one runs."""
    Lectura.objects.filter(
        estado=Lectura.Estado.EN_CURSO, iniciada__lt=timezone.now() - STALE_AFTER
    ).update(estado=Lectura.Estado.FALLIDA, error="Se quedó a medias.", terminada=timezone.now())
    try:
        with transaction.atomic():
            return Lectura.objects.create()
    except IntegrityError:
        raise ReadingFailed("Ya hay una lectura en curso; espera a que termine.") from None


def leer_tienda():
    """Read the whole store and keep it. Return the good `Lectura`, or raise `ReadingFailed`."""
    reading = _start()
    visit = _Visit()
    try:
        products = [_product(visit.get(url), url) for url in _sheet_links(visit)]
        with transaction.atomic():
            for product in products:
                product.lectura = reading
            ProductoLeido.objects.bulk_create(products)
            reading.estado = Lectura.Estado.BUENA
            reading.paginas = visit.pages
            reading.terminada = timezone.now()
            reading.save()
    except BaseException as error:
        reason = str(error) if isinstance(error, ReadingFailed) else type(error).__name__
        logger.warning("The reading of the store failed: %s", reason)
        Lectura.objects.filter(pk=reading.pk).update(
            estado=Lectura.Estado.FALLIDA,
            error=reason[:200],
            paginas=visit.pages,
            terminada=timezone.now(),
        )
        raise
    return reading
