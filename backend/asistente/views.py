"""`/api/v1/asistente/mensajes/`: the chat of the store.

GET gives the conversation of who signed in, POST sends a message and DELETE erases the
conversation. A visitor may ask; of theirs only a masked alert is kept, when a rule stops the
message. These are plain Django views, so the CSRF check covers visitors too.
"""

from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from asistente import cerebro
from asistente.models import Alerta, Mensaje
from asistente.visita import huella
from cuentas.identidad import cuenta_de
from panel.access import panel_admin_required
from ventas import catalog, throttle
from ventas.views.comun import BodyRefused, json_body

MESSAGE_MAX_LENGTH = 500
# 500 characters written as JSON escapes, and the rest of the object.
BODY_MAX_BYTES = 8 * 1024
MESSAGES_PER_MINUTE = 20
MESSAGES_SHOWN = 50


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
    who = f"cuenta:{cuenta}" if cuenta else f"visita:{throttle.client_ip(request)}"
    if throttle.count(f"asistente:{who}", 60) > MESSAGES_PER_MINUTE:
        return _refused("Vas muy rápido. Espera un minuto y vuelve a escribir.", 429)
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
    day = timezone.localdate().isoformat()
    mark = "" if cuenta else huella(throttle.client_ip(request), day)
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


@panel_admin_required
@require_POST
def revisar_alerta(request, pk):
    """Mark a row of Ajustes → Seguridad as seen: that alert and the older ones of its person.

    `pk` is the newest one the row showed, so what came in after is still waiting.
    """
    alert = Alerta.objects.filter(pk=pk).first()
    if alert is not None:
        same = Alerta.objects.filter(
            pk__lte=alert.pk, revisada__isnull=True, cuenta=alert.cuenta, huella=alert.huella
        )
        if alert.es_descuido:
            same = same.filter(tipo__in=Alerta.DESCUIDOS)
        else:
            same = same.exclude(tipo__in=Alerta.DESCUIDOS)
        same.update(revisada=timezone.now(), revisada_por=request.user.get_username()[:100])
    messages.success(request, "Marcado como revisado.")
    return redirect(f"{reverse('panel:ajustes')}?seccion=seguridad")
