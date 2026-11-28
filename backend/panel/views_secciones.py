"""The panel sections of round 3: Lealtad, Asistente, Agenda and Productividad.

Each is a guarded page of its own; until the store has their data, the templates draw example
cards marked as examples (Eduardo: no "próximamente"). No chatbot and no n8n here.
"""

from django.shortcuts import render
from django.views.decorators.http import require_safe

from panel.access import panel_admin_required


def _section(template):
    @panel_admin_required
    @require_safe
    def view(request):
        return render(request, template)

    view.__name__ = template.rsplit("/", 1)[-1].removesuffix(".html")
    return view


lealtad = _section("panel/lealtad.html")
asistente = _section("panel/asistente.html")
agenda = _section("panel/agenda.html")
productividad = _section("panel/productividad.html")
