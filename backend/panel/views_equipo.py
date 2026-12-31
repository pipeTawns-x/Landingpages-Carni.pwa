"""The team (POST), from Trabajadores: who is in it, who delivers today and who prepares each order.

Search an account by phone, add it to the team, take it off or turn its delivery switch.

The account found waits in the session of the admin until it is confirmed, so the browser never
chooses which account is added.
"""

from django import forms
from django.contrib import messages
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from cuentas import bloqueo, equipo, turnos
from panel import ajustes as data
from panel.access import panel_admin_required
from ventas.models import PanelOrder

CANDIDATE_KEY = "equipo_candidato"
SUSPENDED = (
    "Esa cuenta no tiene acceso a la tienda. Devuélveselo en Asistente, Mensajes de riesgo, y "
    "búscala otra vez."
)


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
        messages.error(
            request,
            "No hay una cuenta con ese teléfono comprobado. Pídele que se registre en la tienda "
            "y escriba el código que le llega por SMS.",
        )
        return
    if bloqueo.esta_bloqueada(found.id):
        messages.error(request, SUSPENDED)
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
    del request.session[CANDIDATE_KEY]
    # The owner may have closed the account after the search, from another tab.
    if bloqueo.esta_bloqueada(candidate["account"]):
        messages.error(request, SUSPENDED)
        return
    equipo.agregar(candidate["account"], name)
    messages.success(request, f"Listo: {name} ya está en el equipo.")


def _row(request):
    """The row the form names, or None when it is not a number."""
    row = request.POST.get("id", "")
    return int(row) if row.isdecimal() and len(row) < 12 else None


def _remove(request):
    done = equipo.quitar(_row(request))
    if done is None:
        return
    worker, half_done = done
    text = f"Listo: {worker.name} ya no está en el equipo."
    if half_done:
        text += (
            " Dejó un pedido en preparación: dáselo a otra persona desde Pedidos."
            if half_done == 1
            else f" Dejó {half_done} pedidos en preparación: dáselos a otra persona desde Pedidos."
        )
    messages.success(request, text)


def _switch(request):
    """«Reparte hoy»: it stays as it was left until somebody turns it again."""
    done = equipo.poner_reparto(_row(request), request.POST.get("activo") == "1")
    if done is None:
        messages.error(request, "Esa persona ya no está en el equipo.")
        return
    worker, half_done = done
    if not worker.delivers:
        messages.success(request, f"Listo: {worker.name} vuelve a preparar pedidos.")
        return
    text = f"Listo: {worker.name} reparte desde ahora."
    if half_done:
        text += (
            " Todavía prepara un pedido; lo termina antes de salir."
            if half_done == 1
            else f" Todavía prepara {half_done} pedidos; los termina antes de salir."
        )
    messages.success(request, text)


def _mode(request):
    """How the orders reach who prepares them: the store deals them out or each one takes theirs."""
    automatic = request.POST.get("automatico") == "1"
    turnos.poner_modo(automatic, request.user.get_username())
    messages.success(
        request,
        "Listo: cada pedido es para el primero que se desocupa y tiene abierto su tablero."
        if automatic
        else "Listo: cada quien toma sus pedidos, y el más rápido se lo queda.",
    )


ACTIONS = {
    "buscar": _search,
    "agregar": _add,
    "quitar": _remove,
    "reparto": _switch,
    "modo": _mode,
}


@panel_admin_required
@require_POST
def cambiar(request):
    action = ACTIONS.get(request.POST.get("accion", ""))
    if action is None:
        return HttpResponseBadRequest("Acción desconocida.")
    action(request)
    return redirect("panel:trabajadores")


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
        equipo.activos().filter(pk=int(row)).first() if row.isdecimal() and len(row) < 12 else None
    )
    if worker is None:
        messages.error(request, "Elige a alguien del equipo.")
    elif order.status not in equipo.PREPARING_STATUSES:
        messages.error(request, "Ese pedido ya no está en preparación.")
    else:
        equipo.asignar(order, worker)
        messages.success(request, f"Listo: ese pedido lo prepara {worker.name}.")
    return _back(request)
