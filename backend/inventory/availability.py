"""When a product can be ordered (20261128000003_disponibilidad.sql, Eduardo's round 2).

The owner marks a product "sin stock hasta nuevo aviso" (`out_until_notice`) or "disponible a
partir de HH:MM" (`available_from`, the next occurrence of that time in Mexico City: today, or
tomorrow when it already passed). In production the `django` role cannot write `products`: the
SECURITY DEFINER `set_product_availability` checks and writes. On SQLite (tests and the local
preview) the same rules run over the ORM, as `inventory.stock` does for the ledger.
"""

import re
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db import connection, transaction
from django.utils import timezone

from inventory.sources import InventoryError

STATES = ("available", "out_until_notice", "available_from")
MEXICO_CITY = ZoneInfo("America/Mexico_City")
_HHMM = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")


def next_occurrence(hhmm: str, now: datetime | None = None) -> datetime:
    """`HH:MM` in Mexico City, today if still ahead, else tomorrow (aware datetime)."""
    local_now = (now or timezone.now()).astimezone(MEXICO_CITY)
    hours, minutes = (int(part) for part in hhmm.split(":"))
    at = datetime.combine(local_now.date(), time(hours, minutes), tzinfo=MEXICO_CITY)
    return at if at > local_now else at + timedelta(days=1)


def _check(state, hhmm, staff_ref):
    if state not in STATES:
        raise InventoryError(
            "invalid_availability", "available, out_until_notice or available_from"
        )
    if (state == "available_from") != bool(hhmm):
        raise InventoryError("invalid_time", "only available_from takes a time, and it needs one")
    if state == "available_from" and not _HHMM.fullmatch(hhmm):
        raise InventoryError("invalid_time", "HH:MM between 00:00 and 23:59")
    who = (staff_ref or "").strip()
    if not who or len(who) > 100:
        raise InventoryError("invalid_staff_ref", "who did it, at most 100 characters")


def set_availability(product_id: int, state: str, hhmm: str | None, staff_ref: str | None):
    """Mark the product; return its (availability, available_from)."""
    hhmm = (hhmm or "").strip() or None
    _check(state, hhmm, staff_ref)
    if connection.vendor == "postgresql":
        from ventas import services

        result = services.get_gateway().set_product_availability(product_id, state, hhmm, staff_ref)
        return result["availability"], result["available_from"]
    from inventory.models import Product

    at = next_occurrence(hhmm) if state == "available_from" else None
    with transaction.atomic():
        if not Product.objects.select_for_update().filter(pk=product_id).exists():
            raise InventoryError("product_not_found", str(product_id))
        Product.objects.filter(pk=product_id).update(availability=state, available_from=at)
    return state, at
