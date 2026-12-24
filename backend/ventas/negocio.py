"""The business data every public page shows: name, motto, contact and opening hours.

The admin changes the phone, the WhatsApp, the address and the hours in Ajustes (`StoreProfile`);
with no row saved, the pages say what `DEFAULTS` says. Every place that shows them reads
`current()`: the context processor of the templates, the ticket of the counter and the data for the
search engines. One e-mail, the one of the footer (#3439, A10).
"""

import datetime
import re
from types import SimpleNamespace
from typing import NamedTuple
from urllib.parse import quote

from django.core.cache import cache
from django.db import DatabaseError

from ventas.models import StoreProfile

DEFAULTS = {
    "phone": "4442715470",
    "whatsapp": "4442715470",
    "email": "contacto@carniceriasenmisericordia.com",
    "street": "Agua Marina 110, Manuel J. Othón",
    "city": "78150 San Luis Potosí, S.L.P.",
    "open_days": "123456",
    "opens": datetime.time(8),
    "closes": datetime.time(17),
    "closed_on_holidays": True,
}

# "1" is Monday, like `date.isoweekday()`.
DAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
SCHEMA_DAYS = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
_PLURAL = {"sábado": "sábados", "domingo": "domingos"}

CACHE_KEY = "store-profile"
# A page asks the database once a minute at most; `forget` makes a change show at once.
CACHE_SECONDS = 60


class Schedule(NamedTuple):
    """When the store is open, for the code that counts with it: `HORARIO` is what a page says."""

    days: str
    opens: datetime.time
    closes: datetime.time


def _places(days):
    return sorted({int(day) - 1 for day in days})


def _in_a_row(places):
    return len(places) > 2 and places[-1] - places[0] == len(places) - 1


def _listed(words):
    return " y ".join(filter(None, (", ".join(words[:-1]), words[-1])))


def open_days_text(days):
    """«Lunes a sábado», «Lunes, miércoles y viernes» or «Todos los días»."""
    places = _places(days)
    if len(places) == len(DAYS):
        return "Todos los días"
    names = [DAYS[place] for place in places]
    said = f"{names[0]} a {names[-1]}" if _in_a_row(places) else _listed(names)
    return said.capitalize()


def closed_text(days, holidays):
    """«Domingos y festivos, cerrado»."""
    open_places = _places(days)
    names = [day for place, day in enumerate(DAYS) if place not in open_places]
    closed = [_PLURAL.get(name, name) for name in names] + (["festivos"] if holidays else [])
    if not closed:
        return "También abrimos en días festivos"
    return f"{_listed(closed)}, cerrado".capitalize()


def schema_days(days):
    """The days as schema.org writes them: «Mo-Sa» or «Mo,We,Fr»."""
    places = _places(days)
    if _in_a_row(places):
        return f"{SCHEMA_DAYS[places[0]]}-{SCHEMA_DAYS[places[-1]]}"
    return ",".join(SCHEMA_DAYS[place] for place in places)


def described(profile):
    """What the templates read, from a `StoreProfile` or anything with its fields."""
    phone, postcode = profile.phone, re.search(r"\b\d{5}\b", profile.city)
    store = {
        "nombre": "Carnicería El Señor de La Misericordia",
        "lema": "Siempre contando con la mejor calidad y frescura",
        "telefono": f"+52 {phone[:3]} {phone[3:6]} {phone[6:]}",
        "telefono_e164": f"+52{phone}",
        "telefono_href": f"tel:+52{phone}",
        "correo": profile.email,
        "whatsapp_href": f"https://wa.me/52{profile.whatsapp}",
        "direccion": (profile.street, profile.city),
        "codigo_postal": postcode.group() if postcode else "",
        "mapa_href": "https://www.google.com/maps/search/?api=1&query="
        + quote(f"{profile.street}, {profile.city}"),
        "facebook": "https://www.facebook.com/profile.php?id=100054786668816",
        "instagram": "https://www.instagram.com/carniceria.misericordia/",
    }
    hours = {
        "dias": open_days_text(profile.open_days),
        "abre": f"{profile.opens.hour}:{profile.opens:%M}",
        "cierra": f"{profile.closes.hour}:{profile.closes:%M}",
        "cerrado": closed_text(profile.open_days, profile.closed_on_holidays),
        "schema": f"{schema_days(profile.open_days)} {profile.opens:%H:%M}-{profile.closes:%H:%M}",
        "abierto": Schedule(profile.open_days, profile.opens, profile.closes),
    }
    return store, hours


NEGOCIO, HORARIO = described(SimpleNamespace(**DEFAULTS))


def current():
    """The store and its hours, in force. A database that does not answer never closes a page."""
    found = cache.get(CACHE_KEY)
    if found is None:
        try:
            profile = StoreProfile.objects.first()
        except DatabaseError:
            return NEGOCIO, HORARIO
        found = described(profile) if profile else (NEGOCIO, HORARIO)
        cache.set(CACHE_KEY, found, CACHE_SECONDS)
    return found


def schedule():
    """The `Schedule` in force."""
    return current()[1]["abierto"]


def forget():
    """Read the row again on the next page: call it after saving a `StoreProfile`."""
    cache.delete(CACHE_KEY)
