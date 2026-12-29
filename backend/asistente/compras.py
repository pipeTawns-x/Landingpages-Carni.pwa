"""The one door to the purchases of an account.

The accounts app exposes what a customer bought. Until it is connected here, `ultima_compra`
raises `ComprasNoDisponibles` and the chat says so. The account it receives comes only from
`cuentas.identidad.cuenta_de(request)`; it must return purchases of that account and no other.
"""

import datetime
import uuid
from decimal import Decimal
from typing import NamedTuple


class Compra(NamedTuple):
    fecha: datetime.datetime
    articulos: str  # "1.5 kg Arrachera, 2 pz Chorizo"
    total: Decimal  # pesos


class ComprasNoDisponibles(Exception):
    """The purchases cannot be read now."""


def ultima_compra(cuenta: uuid.UUID) -> Compra | None:
    """The newest purchase of `cuenta`, or None when it has none."""
    raise ComprasNoDisponibles
