"""Find what a message talks about in the last reading, and confirm it with the catalogue.

The reading says what our store shows; the price and the stock of an answer are those of the
moment, from `ventas.catalog`.
"""

import re
from decimal import Decimal
from typing import NamedTuple

from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.html import strip_tags

from asistente import cocina, comida
from asistente.texto import plain, words
from ventas import catalog

MAX_PRODUCTS = 4
# Words that say nothing about which product is asked for.
_EMPTY = frozenset(
    [
        "a",
        "al",
        "algo",
        "ahora",
        "antes",
        "ayer",
        "bien",
        "buen",
        "buena",
        "buenas",
        "buenos",
        "como",
        "con",
        "cual",
        "cuales",
        "cuando",
        "cuanto",
        "cuantos",
        "cuesta",
        "cuestan",
        "cocinar",
        "comer",
        "comida",
        "comprar",
        "compre",
        "dame",
        "de",
        "del",
        "dia",
        "dias",
        "donde",
        "el",
        "ella",
        "en",
        "eres",
        "es",
        "eso",
        "esta",
        "estan",
        "este",
        "esto",
        "favor",
        "gracias",
        "gramos",
        "ha",
        "hacer",
        "hago",
        "hay",
        "hola",
        "hoy",
        "kg",
        "kilo",
        "kilos",
        "la",
        "las",
        "le",
        "les",
        "libra",
        "libras",
        "lo",
        "los",
        "manejan",
        "mas",
        "me",
        "mejor",
        "menos",
        "mi",
        "mis",
        "muy",
        "necesito",
        "no",
        "nos",
        "o",
        "otra",
        "otro",
        "para",
        "pedido",
        "pedir",
        "pero",
        "pieza",
        "piezas",
        "pesos",
        "por",
        "porfa",
        "precio",
        "precios",
        "preparar",
        "preparo",
        "que",
        "quiero",
        "quisiera",
        "quiere",
        "receta",
        "recetas",
        "saber",
        "sal",
        "pimienta",
        "aceite",
        "se",
        "sin",
        "si",
        "son",
        "su",
        "sus",
        "tambien",
        "tal",
        "te",
        "tiempo",
        "tienen",
        "tienes",
        "tu",
        "tus",
        "un",
        "una",
        "unas",
        "uno",
        "unos",
        "vale",
        "venden",
        "ver",
        "y",
        "ya",
        "yo",
        "ayuda",
        "duda",
        "factura",
        "informacion",
        "info",
        "recomendacion",
        "recomendaciones",
        "cotizacion",
    ]
)
# Kinds of thing the store does sell: asking for one is never "we do not sell that".
_GENERIC = frozenset(
    [
        "carne",
        "carnes",
        "corte",
        "cortes",
        "res",
        "cerdo",
        "pollo",
        "embutido",
        "embutidos",
        "producto",
        "productos",
        "parrilla",
        "asar",
        "asada",
        "asado",
        "oferta",
        "ofertas",
        "promocion",
        "descuento",
        "descuentos",
        "paquete",
        "paquetes",
        "catalogo",
        "tarjeta",
        "efectivo",
    ]
)
_ASKS_FOR = re.compile(
    r"\b(?:quiero|quisiera|busco|necesito|tienen|tienes|venden|manejan|hay|receta (?:de|con|para)|"
    r"precio (?:de|del)|cuanto (?:cuesta|vale|cuestan)|cuanto (?:es|sale) )"
    r"\s+(?:(?:el|la|los|las|un|una|unos|unas|algo de)\s+)?([a-z]{3,})"
)


def _singular(word):
    if len(word) > 4 and word.endswith("es"):
        return word[:-2]
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def _terms(text):
    """The words that may name a product, with the place of each one in the message.

    Each pair is joined too: "rib eye" is "ribeye".
    """
    said = words(text)
    places = {}
    for place, word in enumerate(said):
        if word not in _EMPTY and len(word) > 2:
            places.setdefault(word, place)
            places.setdefault(_singular(word), place)
        if place + 1 < len(said):
            places.setdefault(word + said[place + 1], place)
    return places


class _Match(NamedTuple):
    points: int
    place: int  # in the message
    own: bool  # named by more than the kind of meat ("res", "pollo")


def _match(item, terms):
    """How the message names `item`, or None."""
    name = [w for w in words(item.nombre) if w not in _EMPTY]
    said = [w if w in terms else _singular(w) for w in name if len(w) > 2]
    said = [w for w in said if w in terms]
    whole = "".join(name)
    if whole in terms:
        return _Match(10 + 3 * len(said), min(terms[w] for w in (whole, *said)), True)
    if not said:
        return None
    return _Match(3 * len(said), min(map(terms.get, said)), any(w not in _GENERIC for w in said))


def _ranked(reading, text):
    """The products of the reading the message names, best first and then as they were said.

    With them, True when only their kind of meat was named.
    """
    terms = _terms(text)
    if not terms:
        return [], False
    items = list(reading.productos.all())
    found = [(match, item) for item in items if (match := _match(item, terms))]
    own = [(match, item) for match, item in found if match.own]
    kind = bool(found) and not own
    # "molida de res" is not asking for every cut of beef.
    found = own or found
    if not found:
        # Nothing by name: a use ("para hamburguesas") may be in the description.
        useful = {t for t in terms if len(t) > 3 and t not in _GENERIC} | (
            terms.keys() & {"asar", "asada"}
        )
        counted = [(len(useful & set(words(item.descripcion))), item) for item in items]
        found = [(_Match(count, 0, True), item) for count, item in counted if count]
    found.sort(key=lambda pair: (-pair[0].points, pair[0].place, pair[1].nombre))
    return [item for _, item in found], kind


def _stock(product):
    """The words of the stock, with the one template that writes them."""
    html = render_to_string(
        "ventas/parciales/_existencias.html", {"producto": product, "clase": "x"}
    )
    return " ".join(strip_tags(html).split())


def card(product):
    """What the chat shows of a product, with the price of this moment already in pesos."""
    return {
        "id": product.pk,
        "nombre": product.name,
        "precio": f"${product.current_price:,.2f} / {product.unit_label}",
        "foto": product.image_src or "",
        "direccion": reverse("ventas:producto", args=[product.pk]),
    }


class Found(NamedTuple):
    card: dict
    price: Decimal
    stock: str
    cooking: tuple | None  # (degrees, words) of `cocina.temperature`
    method: str  # `cocina.method`
    delicate: bool  # ground meat, chicken or pork: never raw nor pink


def _on_sale(ids):
    live = {p.pk: p for p in catalog.active_products().filter(pk__in=ids)}
    return [live[pk] for pk in ids if pk in live]


def _found(product):
    return Found(
        card(product),
        product.current_price,
        _stock(product),
        cocina.temperature(product),
        cocina.method(product),
        comida.delicate([product.name, product.category.name]),
    )


def confirmed(ids):
    """The products of `ids` the store sells now, in that order."""
    return [_found(product) for product in _on_sale(ids)]


class Search(NamedTuple):
    """What a message talks about, as the store sells it at this moment."""

    found: list | tuple = ()  # of `Found`, at most MAX_PRODUCTS
    gone: bool = False  # what was named is no longer on sale
    more: int = 0  # how many others match too
    kind: bool = False  # only a kind of meat was named: "¿qué tienen de cerdo?"


def buscar(reading, text):
    items, kind = _ranked(reading, text)
    if not items:
        return Search()
    on_sale = _on_sale([item.producto_id for item in items])
    more = max(0, len(on_sale) - MAX_PRODUCTS)
    return Search([_found(p) for p in on_sale[:MAX_PRODUCTS]], not on_sale, more, kind)


def asks_for_something_else(text):
    """True when the message asks for a thing by name that is not a kind we sell."""
    asked = _ASKS_FOR.search(plain(text))
    if asked is None:
        return False
    thing = asked.group(1)
    if re.fullmatch(r"\w{2,}(?:ar|er|ir|arlo|erlo|irlo|arme|erme|irme)", thing):
        return False  # a verb ("quiero preguntar"), not a thing
    return thing not in _EMPTY and thing not in _GENERIC and _singular(thing) not in _GENERIC
