"""The cash closes as a sheet for Excel: a row for each one, for whoever keeps the accounts."""

from collections.abc import Iterator

from django.utils import timezone

from ventas import corte
from ventas.models import CashMethod

# A text that starts like this runs as a formula when the sheet is opened.
FORMULA = ("=", "+", "-", "@", "\t", "\r")

HEADINGS = (
    "Corte de caja",
    "Desde",
    "Hasta",
    "Cerró",
    "Vendido en la tienda",
    # Dollars are not pesos: whoever adds up the columns has to see it.
    *(f"{one.label} (US$)" if one == CashMethod.DOLLARS else one.label for one in CashMethod),
    "Pagado en línea",
    "Abrió con",
    "Se sacó",
    "Para qué",
    "Debía haber en la caja",
    "Se contó en la caja",
    "Diferencia",
    "Nota",
)


def rows() -> Iterator[tuple]:
    """The headings and then the closes, the oldest first."""
    yield HEADINGS
    for close in corte.by_way_of_paying():
        drawer = next((one for one in close.counts.all() if one.method == CashMethod.CASH), None)
        yield (
            close.number,
            _moment(close.since),
            _moment(close.until),
            _text(close.closed_by_name),
            _money(close.sold),
            *(_money(getattr(close, corte.sold_by(method))) for method in CashMethod),
            _money(close.online_amount),
            _money(close.opening_cash),
            _money(close.cash_out),
            _text(close.cash_out_reason),
            _money(drawer and drawer.expected),
            _money(drawer and drawer.counted),
            _money(close.difference),
            _text(close.note),
        )


def _moment(value) -> str:
    return f"{timezone.localtime(value):%Y-%m-%d %H:%M}"


def _money(value) -> str:
    return "" if value is None else f"{value:.2f}"


def _text(value) -> str:
    return f"'{value}" if value.startswith(FORMULA) else value
