"""The one door to the purchases of an account.

The account it receives comes only from `cuentas.identidad.cuenta_de(request)`; it returns
purchases of that account and no other (`cuentas.compras.compras_de`).
"""

import datetime
import uuid
from decimal import Decimal
from typing import NamedTuple

from django.db import DatabaseError
from django.utils import timezone

from cuentas.compras import compras_de
from ventas.views.comun import items_summary


class Compra(NamedTuple):
    fecha: datetime.datetime
    articulos: str  # "1.5 kg Arrachera, 2 pz Chorizo"
    total: Decimal  # pesos


class ComprasNoDisponibles(Exception):
    """The purchases cannot be read now."""


def ultima_compra(cuenta: uuid.UUID) -> Compra | None:
    """The newest purchase of `cuenta`, or None when it has none. A cancelled order is not one."""
    try:
        order = compras_de(cuenta).exclude(status="cancelled").first()
    except DatabaseError:
        raise ComprasNoDisponibles from None
    if order is None:
        return None
    return Compra(timezone.localtime(order.created_at), items_summary(order.lines), order.total_mxn)
