"""The team (POST): Ajustes → Equipo, and who prepares each order.

Search an account by phone, add it to the team or take it off.

The account found waits in the session of the admin until it is confirmed, so the browser never
chooses which account is added.
"""

from django import forms
from django.contrib import messages
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from cuentas import equipo
from panel import ajustes as data
from panel.access import panel_admin_required
from ventas.models import PanelOrder

CANDIDATE_KEY = "equipo_candidato"


def _search(request):
    request.session.pop(CANDIDATE_KEY, None)
    field = data.PhoneField(error_messages={"required": "Escribe los 10 dígitos del número."})
    try:
        phone = field.clean(request.POST.get("phone", ""))
    except forms.ValidationError as error:
        messages.error(request, error.messages[0])
        return
    found = equipo.buscar(phone)
    if found is None:
        messages.error(request, "No hay una cuenta con ese teléfono.")
        return
    request.session[CANDIDATE_KEY] = {"account": str(found.id), "name": found.masked_name}


def _add(request):
    candidate = request.session.get(CANDIDATE_KEY)
    if not candidate:
        messages.error(request, "Busca el teléfono otra vez.")
        return
    name = request.POST.get("name", "").strip()[:60]
    if not name:
        messages.error(request, "Escribe cómo le dices.")
        return
    equipo.agregar(candidate["account"], name)
    del request.session[CANDIDATE_KEY]
    messages.success(request, f"Listo: {name} ya está en el equipo.")


def _remove(request):
    row = request.POST.get("id", "")
    worker = equipo.quitar(int(row)) if row.isdigit() and len(row) < 12 else None
    if worker is not None:
        messages.success(request, f"Listo: {worker.name} ya no está en el equipo.")


ACTIONS = {"buscar": _search, "agregar": _add, "quitar": _remove}


@panel_admin_required
@require_POST
def cambiar(request):
    action = ACTIONS.get(request.POST.get("accion", ""))
    if action is None:
        return HttpResponseBadRequest("Acción desconocida.")
    action(request)
    return redirect(data.SECTIONS["equipo"].url)


def _back(request):
    """The page the choice came from when it is of this site, else the board."""
    target = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(target)
    return redirect("orders:board")


@panel_admin_required
@require_POST
def asignar(request, pk):
    """Choose who of the team prepares an order, from its ticket or its page."""
    order = get_object_or_404(PanelOrder, pk=pk)
    row = request.POST.get("trabajador", "")
    worker = (
        equipo.activos().filter(pk=int(row)).first() if row.isdigit() and len(row) < 12 else None
    )
    if worker is None:
        messages.error(request, "Elige a alguien del equipo.")
    elif order.status not in equipo.PREPARING_STATUSES:
        messages.error(request, "Ese pedido ya no está en preparación.")
    else:
        equipo.asignar(order, worker)
        messages.success(request, f"Listo: ese pedido lo prepara {worker.name}.")
    return _back(request)
