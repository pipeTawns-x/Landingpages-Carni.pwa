"""The big number of a card: `{% load cifras %}` and then `{% big_money metrics.ticket %}`.

The pesos lead and the cents are half their size, as on a price sign. It is the server twin of
src/ventas/CifraGrande.tsx, so the cards Django draws and the ones of the island look the same.
"""

from django import template
from django.template.defaultfilters import floatformat

register = template.Library()


@register.inclusion_tag("ventas/_big_figure.html")
def big_money(amount):
    """An amount in pesos, whole for a screen reader and split in two sizes for the eye.

    `amount` is what the database wrote, text or Decimal. What is not a number leaves a dash: the
    card says that it has no figure, and the page never fails because of one.
    """
    text = floatformat(amount, "2g")
    pesos, point, cents = text.rpartition(".")
    if not point:
        return {"text": "—", "lead": "—", "tail": ""}
    return {"text": f"${text}", "lead": f"${pesos}", "tail": f".{cents}"}
