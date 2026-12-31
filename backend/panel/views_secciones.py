"""Asistente, Productividad and the forms of the affiliate plan of Clientes.

No n8n and no AI call: what the assistant suggests and answers are rules over real data.
"""

from datetime import timedelta

from django.db import DatabaseError
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from asistente import resumen
from cuentas import equipo
from inventory.models import Product
from panel import agenda, metrics
from panel import asistente as chat
from panel import inventario as pages
from panel.access import only_looks, panel_admin_required
from panel.views_equipo import CANDIDATE_KEY
from ventas import productividad as team
from ventas.models import StockMovement
from ventas.numeros import ungroup
from ventas.ventana import DeliveryWindow
from ventas.views.grafica import is_ajax, sales_by_cut

SLOW_DAYS = 10
# From how many products the ones to restock share a card.
LOW_CARDS = 2
# What fits in the two lines of a card on the narrowest phone, with «y 32 más» after it.
NAMES_LENGTH = 40


def name_some(names, total):
    """The names that fit in a card and how many are left: «Alas, Bistec y 32 más»."""
    shown = names[:1]
    for name in names[1:]:
        if len(", ".join([*shown, name])) > NAMES_LENGTH:
            break
        shown.append(name)
    if rest := total - len(shown):
        return f"{', '.join(shown)} y {rest} más"
    return " y ".join(filter(None, (", ".join(shown[:-1]), shown[-1])))


def _suggestions(late):
    """What the data suggests doing today, the late orders (`late` of them) among it."""
    found = []
    low = metrics.low_stock()
    if len(low) > LOW_CARDS:
        # Many at once are one errand, not a wall of cards.
        found.append(
            {
                "kind": "low_stock",
                "title": f"{len(low)} productos por reponer",
                "text": name_some([row["name"] for row in low], len(low)) + ".",
                "url": pages.address(estado="agotado" if low[-1]["is_out"] else ""),
            }
        )
        low = []
    for row in low:
        found.append(
            {
                "kind": "low_stock",
                "title": f"Stock bajo: {row['name']}",
                "text": (
                    f"Quedan {row['stock']} {row['unit']}. Anota lo que llegue con «Stock +»."
                ),
                "url": reverse("panel:inventario"),
            }
        )
    plural = "" if late == 1 else "s"
    if late:
        found.append(
            {
                "kind": "late",
                "title": f"{late} pedido{plural} atrasado{plural}",
                "text": "Ya pasó su hora de entrega.",
                "url": reverse("orders:board"),
            }
        )
    since = timezone.now() - timedelta(days=SLOW_DAYS)
    # Sold by itself is in the orders; sold inside a package, only in the book of the stock.
    sold = [cut["id"] for cut in sales_by_cut(timezone.localdate(), SLOW_DAYS)["cortes"]]
    left = StockMovement.objects.filter(reason="sale", created_at__gte=since).values("product_id")
    idle = Product.objects.filter(is_active=True, stock__gt=0).exclude(pk__in=sold)
    idle = idle.exclude(pk__in=left)
    names = list(idle.order_by("-stock", "name").values_list("name", flat=True))
    if names:
        found.append(
            {
                "kind": "slow_mover",
                "title": f"Sin ventas en {SLOW_DAYS} días",
                "text": name_some(names, len(names)) + ". Prueba con un descuento.",
                "url": pages.address("descuentos"),
            }
        )
    return found


def _greeting():
    hour = timezone.localtime().hour
    if 5 <= hour < 12:
        return "Buenos días"
    return "Buenas tardes" if 12 <= hour < 19 else "Buenas noches"


def _risk(request):
    """The messages of risk; None for a guest, who does not see the accounts of the customers."""
    if only_looks(request):
        return None
    try:
        return resumen.riesgo()
    except DatabaseError:
        return {"no_se_pudo": True}


def _asistente(request, **answered):
    try:
        open_orders, late = DeliveryWindow.current().count()
        suggestions = _suggestions(late)
    except DatabaseError:
        open_orders = late = suggestions = None  # the page says they could not be read
    context = {
        "greeting": _greeting(),
        "open_orders": open_orders,
        "late": late,
        "start": chat.START,
        "question_max": chat.QUESTION_MAX,
        "suggestions": suggestions,
        "agenda": agenda.month(request.GET),
        "riesgo": _risk(request),
        **answered,
    }
    return render(request, "panel/asistente.html", context)


@panel_admin_required
@require_safe
def asistente(request):
    """Asistente: the chat, what to do today, the messages of risk and the Agenda."""
    return _asistente(request)


@panel_admin_required
@require_POST
def asistente_mensaje(request):
    """One question of the chat: the script gets the answer alone, a plain form the whole page.

    By POST, so what is asked (the phone of a customer, for one) never stays in an address.
    """
    question = (request.POST.get("sugerida") or request.POST.get("pregunta", "")).strip()
    question = question[: chat.QUESTION_MAX]
    reply = chat.reply(question, request.POST.get("antes", ""), accounts=not only_looks(request))
    if is_ajax(request):
        return render(request, "panel/parciales/chat_respuesta.html", {"reply": reply})
    return _asistente(request, question=question, reply=reply)


@panel_admin_required
@require_safe
def trabajadores(request):
    """Trabajadores: the team, who delivers today, how each one is doing and what is stuck."""
    context = team.page_context(request.GET)
    context["candidato"] = request.session.get(CANDIDATE_KEY)
    context["sin_sms"] = not equipo.hay_como_comprobar()
    return render(request, "panel/trabajadores.html", context)


# The forms of Lealtad: plain POST through the doors of 20261128000010, back with a message.
def _decimal(value):
    from decimal import Decimal, InvalidOperation

    try:
        number = Decimal(ungroup(value or ""))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _between(value, low, high):
    """A number of a form between two limits, in cents: the ranges the store accepts."""
    from decimal import Decimal

    number = _decimal(value)
    if number is None or not Decimal(low) <= number <= Decimal(high):
        return None
    return number if number == round(number, 2) else None


def _back(request):
    """Back to Clientes, where the forms of the program live."""
    from django.shortcuts import redirect

    return redirect("panel:clientes")


def _loyalty_door(request, call, done):
    from django.contrib import messages

    from panel.access import PANEL_SESSION_KEY
    from ventas import domain, services

    try:
        call(services.get_gateway(), request.session.get(PANEL_SESSION_KEY))
    except services.GatewayError as error:
        messages.error(request, domain.message_for(error.code))
    except services.GatewayUnavailable:
        messages.error(request, domain.UNAVAILABLE_MESSAGE)
    else:
        messages.success(request, done)
    return _back(request)


def _refuse(request, text):
    from django.contrib import messages

    messages.error(request, text)
    return _back(request)


@panel_admin_required
@require_POST
def lealtad_ajustes(request):
    value = _between(request.POST.get("point_value_mxn"), "0.01", "999999.99")
    if value is None:
        return _refuse(request, "Cada punto vale más de $0, con dos decimales como máximo.")
    minimum = _between(request.POST.get("min_order_mxn"), "0", "999999.99")
    if minimum is None:
        return _refuse(
            request, "La compra mínima va de $0 en adelante, con dos decimales como máximo."
        )
    active = request.POST.get("is_active") in ("1", "on", "true")
    return _loyalty_door(
        request,
        lambda gateway, staff: gateway.set_loyalty_settings(value, minimum, active, staff),
        "Se guardó el programa de lealtad.",
    )


@panel_admin_required
@require_POST
def lealtad_nivel(request):
    raw_id = (request.POST.get("id") or "").strip()
    tier_id = int(raw_id) if raw_id.isdecimal() else None
    if raw_id and tier_id is None:
        return _refuse(request, "Ese nivel ya no existe.")
    spend = _between(request.POST.get("min_spend_mxn"), "0", "9999999999.99")
    if spend is None:
        return _refuse(
            request,
            "El gasto mínimo del nivel va de $0 en adelante, con dos decimales como máximo.",
        )
    pct = _between(request.POST.get("earn_pct"), "0.01", "100")
    if pct is None:
        return _refuse(
            request, "El porcentaje en puntos va de 0.01 a 100, con dos decimales como máximo."
        )
    name = (request.POST.get("name") or "").strip()
    return _loyalty_door(
        request,
        lambda gateway, staff: gateway.save_loyalty_tier(tier_id, name, spend, pct, staff),
        f"Se guardó el nivel {name}.",
    )


@panel_admin_required
@require_POST
def lealtad_nivel_borrar(request):
    raw_id = (request.POST.get("id") or "").strip()
    if not raw_id.isdecimal():
        return _refuse(request, "Ese nivel ya no existe.")
    return _loyalty_door(
        request,
        lambda gateway, staff: gateway.delete_loyalty_tier(int(raw_id), staff),
        "Se borró el nivel.",
    )


@panel_admin_required
@require_POST
def lealtad_puntos(request):
    import uuid

    try:
        user_id = uuid.UUID(request.POST.get("user_id", ""))
        points = int(ungroup(request.POST.get("points") or ""))
    except ValueError:
        return _refuse(request, "Elige un cliente y escribe los puntos (enteros).")
    if request.POST.get("movimiento") == "canje":
        points = -abs(points)
    note = (request.POST.get("note") or "").strip()
    if not note:
        return _refuse(request, "Escribe el motivo del ajuste de puntos.")
    return _loyalty_door(
        request,
        lambda gateway, staff: gateway.adjust_loyalty_points(user_id, points, note, staff),
        "Se ajustaron los puntos.",
    )
