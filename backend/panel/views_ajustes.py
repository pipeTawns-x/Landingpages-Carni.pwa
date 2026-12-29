"""Ajustes (/panel/ajustes/): its sections on one page; `?seccion=` says which one is open."""

from django.contrib import messages
from django.http import HttpResponseNotAllowed
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from cuentas import equipo
from panel import ajustes as data
from panel.access import PANEL_SESSION_KEY, panel_admin_required
from panel.templatetags.superficie import superficie
from panel.views_equipo import CANDIDATE_KEY
from ventas import domain, negocio, services

# Whether something calls `ventas.fx_refresh.refresh_automatic_rate`. Nothing does yet: the public
# source waits for the owner's OK. While it is False, Ajustes says plainly that the rate is typed
# by hand; flip it in the same change that schedules the refresh.
AUTOMATIC_FX_CONNECTED = False


def _current_fx():
    """The rate in force, or None when the database cannot say: its section tells it."""
    try:
        return services.get_gateway().current_fx()
    except (services.GatewayError, services.GatewayUnavailable):
        return None


def _saved(request, form):
    """Save a valid form; what the store refuses is said, and the form stays as it was typed."""
    try:
        messages.success(request, form.save(request.session.get(PANEL_SESSION_KEY)))
    except services.GatewayError as error:
        messages.error(request, domain.message_for(error.code))
    except services.GatewayUnavailable:
        messages.error(request, domain.UNAVAILABLE_MESSAGE)
    else:
        return True
    return False


@panel_admin_required
@require_http_methods(["GET", "HEAD", "POST"])
def ajustes(request):
    """Draw the sections with one open, or save the open one (POST/redirect/GET)."""
    section = data.SECTIONS.get(request.GET.get("seccion", ""))
    sent = None
    if request.method == "POST":
        if section is None or section.form is None:
            return HttpResponseNotAllowed(["GET", "HEAD"])
        sent = section.form(request.POST)
        if sent.is_valid() and _saved(request, sent):
            return redirect(section.url)
    fx, look = _current_fx(), superficie({"request": request})
    current = data.values(request.user, look, fx)
    store, hours = negocio.current()
    context = {
        "open": section,
        "sections": [
            {
                "about": one,
                "value": current[one.key],
                "form": sent if one is section and sent else one.form and one.form.current(),
            }
            for one in data.SECTIONS.values()
        ],
        "base_url": reverse("panel:ajustes"),
        "negocio": store,
        "horario": hours,
        "rings": data.rings(data.active_zones()),
        "look": look,
        "look_url": data.SECTIONS["apariencia"].url,
        "fx": fx,
        "equipo": equipo.activos(),
        "candidato": request.session.get(CANDIDATE_KEY),
        "fx_automatic_connected": AUTOMATIC_FX_CONNECTED,
    }
    return render(request, "panel/ajustes.html", context)
