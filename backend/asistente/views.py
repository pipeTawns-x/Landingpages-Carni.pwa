"""`/api/v1/asistente/mensajes/`: the chat of the store.

GET gives the conversation of who signed in, POST sends a message and DELETE erases the
conversation. A visitor may ask; of theirs only a masked alert is kept, when a rule stops the
message. These are plain Django views, so the CSRF check covers visitors too.

Below them, what the administrator does with the messages of risk of the Asistente: mark them as
seen, close the door to who wrote them and open it again.
"""

import uuid

from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from asistente import cerebro
from asistente.models import Alerta, Mensaje, VisitaCerrada
from asistente.visita import huella
from cuentas import bloqueo
from cuentas.identidad import cuenta_de
from panel.access import panel_admin_required
from ventas import catalog, throttle
from ventas.views.comun import BodyRefused, json_body

MESSAGE_MAX_LENGTH = 500
# 500 characters written as JSON escapes, and the rest of the object.
BODY_MAX_BYTES = 8 * 1024
MESSAGES_PER_MINUTE = 20
MESSAGES_SHOWN = 50
CHAT_CLOSED = "Hoy no podemos atenderte por aquí. Escríbenos por WhatsApp."


def _refused(message, status):
    return JsonResponse({"error": message}, status=status)


def _conversation(cuenta):
    if cuenta is None:
        return {"mensajes": [], "guardada": False}
    last = Mensaje.objects.filter(cuenta=cuenta).order_by("-pk")[:MESSAGES_SHOWN]
    return {
        "mensajes": [
            {
                "rol": m.rol,
                "texto": m.texto,
                "productos": m.productos,
                "fecha": m.creado.isoformat(),
            }
            for m in reversed(last)
        ],
        "guardada": True,
    }


def _send(request, cuenta):
    if cuenta is None and bloqueo.trae_una_bloqueada(request):
        return _refused(bloqueo.SUSPENDED, 403)
    who = f"cuenta:{cuenta}" if cuenta else f"visita:{throttle.client_ip(request)}"
    if throttle.count(f"asistente:{who}", 60) > MESSAGES_PER_MINUTE:
        return _refused("Vas muy rápido. Espera un minuto y vuelve a escribir.", 429)
    today = timezone.localdate()
    mark = "" if cuenta else huella(throttle.client_ip(request), today.isoformat())
    if mark and VisitaCerrada.objects.filter(huella=mark, dia=today).exists():
        return _refused(CHAT_CLOSED, 403)
    try:
        data = json_body(request, BODY_MAX_BYTES)
    except BodyRefused as refusal:
        return _refused("No entendí el mensaje.", refusal.status)
    text = data.get("mensaje")
    text = catalog.clean_query(text).strip() if isinstance(text, str) else ""
    if not text:
        return _refused("Escribe tu mensaje.", 400)
    if len(text) > MESSAGE_MAX_LENGTH:
        return _refused(f"Tu mensaje pasa de {MESSAGE_MAX_LENGTH} letras.", 400)
    answer = cerebro.contestar(text, cuenta, mark)
    return JsonResponse(
        {
            # As it was kept: a card or a password comes back covered.
            "mensaje": text if answer.guardar is None else answer.guardar,
            "respuesta": answer.respuesta,
            "productos": answer.productos,
            "aviso": answer.aviso,
            "modo": answer.modo,
        }
    )


@never_cache
@require_http_methods(["GET", "POST", "DELETE"])
def mensajes(request):
    cuenta = cuenta_de(request)
    if request.method == "POST":
        return _send(request, cuenta)
    if request.method == "DELETE":
        if cuenta is not None:
            Mensaje.objects.filter(cuenta=cuenta).delete()
        return HttpResponse(status=204)
    return JsonResponse(_conversation(cuenta))


def _back():
    return redirect(f"{reverse('panel:asistente')}#riesgo")


def _reviewed(alert, who):
    """Put away that alert and the older ones of the same person: what came after still waits."""
    Alerta.objects.filter(
        pk__lte=alert.pk, revisada__isnull=True, cuenta=alert.cuenta, huella=alert.huella
    ).update(revisada=timezone.now(), revisada_por=who[:100])


@panel_admin_required
@require_POST
def revisar_alerta(request, pk):
    """Mark a person of the list as seen. `pk` is the newest alert the list showed of them."""
    alert = Alerta.objects.filter(pk=pk).first()
    if alert is not None:
        _reviewed(alert, request.user.get_username())
    messages.success(request, "Marcado como revisado.")
    return _back()


def _close_account(alert, who):
    """An account stays out of the whole store until the owner opens it again."""
    bloqueo.bloquear(alert.cuenta, alert.get_tipo_display(), who)
    return "Listo: esa cuenta ya no puede entrar."


def _close_visit(alert, who):
    """A visitor has no account: they lose the chat for the rest of the day."""
    today = timezone.localdate()
    if timezone.localdate(alert.creada) != today:
        raise bloqueo.NoSePuede("Esa visita fue de otro día: hoy ya no la podemos reconocer.")
    VisitaCerrada.objects.get_or_create(
        huella=alert.huella, dia=today, defaults={"cerrada_por": who[:100]}
    )
    return "Listo: esa visita ya no puede usar el chat hoy."


@panel_admin_required
@require_POST
def negar_acceso(request, pk):
    """Close the door to who wrote the alert `pk`, and put their messages away."""
    alert, who = Alerta.objects.filter(pk=pk).first(), request.user.get_username()
    if alert is None:
        messages.error(request, "Ese mensaje ya se borró.")
        return _back()
    try:
        done = (_close_account if alert.cuenta else _close_visit)(alert, who)
    except bloqueo.NoSePuede as refusal:
        messages.error(request, str(refusal))
        return _back()
    _reviewed(alert, who)
    messages.success(request, done)
    return _back()


def _account_of(text):
    try:
        return uuid.UUID(text)
    except ValueError:
        return None


@panel_admin_required
@require_POST
def devolver_acceso(request):
    """Open the door again, to an account or to a visitor of today."""
    account = _account_of(request.POST.get("cuenta", ""))
    if account is not None:
        opened = bloqueo.levantar(account)
    else:
        mine = VisitaCerrada.objects.filter(
            huella=request.POST.get("huella", "")[:8], dia=timezone.localdate()
        )
        opened = bool(mine.delete()[0])
    if opened:
        messages.success(request, "Listo: ya tiene acceso otra vez.")
    else:
        messages.error(request, "Esa persona ya tenía acceso.")
    return _back()
