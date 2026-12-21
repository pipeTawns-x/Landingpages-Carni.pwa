"""Template filters for measures: `{% load medidas %}` and then `{{ quantity_kg|kg }}`.

The filters are pure functions of their value: no database, no settings. Any template of any app
can load them, and a test can call them without a request.
"""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django import template

register = template.Library()

# One gram, in kilos: the precision the store keeps for a quantity (numeric(10,3) in Postgres).
GRAM = Decimal("0.001")
GRAMS_PER_KILO = 1000


def _to_grams_precision(value):
    """`value` as kilos rounded half up to the gram, or None when it is not a weight.

    A weight is a finite number that is not negative. A bool is an int in Python but never a
    weight, and a number too large to round without losing digits is refused too.
    """
    if isinstance(value, bool) or not isinstance(value, int | float | Decimal | str):
        return None
    try:
        # str() keeps a float as written (0.1, not 0.1000000000000000055) and a Decimal exact.
        kilos = Decimal(str(value).strip())
        if not kilos.is_finite() or kilos < 0:
            return None
        return kilos.quantize(GRAM, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None


@register.filter(name="kg")
def kg(value):
    """Kilos written the way a butcher says them: "500 g" under a kilo, "1.250 kg" from a kilo.

    The value is a Decimal, a str or a number. It is rounded to the gram first, so 0.9996 reads
    "1.000 kg" and never "1000 g". None, an empty or unreadable string, a negative number, NaN and
    infinity give "" so the template can chain `|default`.
    """
    kilos = _to_grams_precision(value)
    if kilos is None:
        return ""
    if kilos < 1:
        return f"{int(kilos * GRAMS_PER_KILO)} g"
    return f"{kilos:f} kg"
