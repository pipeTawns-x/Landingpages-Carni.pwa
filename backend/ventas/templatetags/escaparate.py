"""`{% ofertas_vigentes as ofertas %}`: the offers of the landing, for a template without them.

The landing view already hands `ofertas` to its template (`ventas.views.landing`); the rule lives
once in `ventas.catalog.running_offers`, and this tag only wraps it.
"""

from django import template

from ventas import catalog

register = template.Library()


@register.simple_tag
def ofertas_vigentes():
    return catalog.running_offers()
