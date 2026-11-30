"""The panel sections of round 3: Lealtad, Asistente, Agenda and Productividad.

Each is a guarded page of its own. Where the store has the data, the context carries it; where
it does not (loyalty, worker accounts), the templates draw example cards marked as examples
(Eduardo: no "próximamente"). No chatbot, no n8n, no AI call: the assistant's suggestions are
rules over real data.
"""

from datetime import timedelta

from django.db import DatabaseError
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from inventory.models import Product
from panel import metrics
from panel.access import panel_admin_required
from ventas.models import (
    LoyaltyCustomer,
    LoyaltySettings,
    LoyaltyTier,
    PanelOrder,
    ShopSettings,
    StockMovement,
)
from ventas.views.comun import with_labels
from ventas.views.tablero import BOARD_LABELS, BOARD_STATUSES

OPEN = ("confirmed", "preparing", "ready")
SLOW_DAYS = 10
SLOW_LIMIT = 5


def threshold_words(minutes):
    """The board's wording of the late threshold: "más de 4 h", or "más de 90 min"."""
    if minutes % 60 == 0:
        return f"más de {minutes // 60} h"
    return f"más de {minutes} min"


def late_after_minutes():
    """The board's threshold: the store's delivery window (shop_settings), in minutes."""
    return (ShopSettings.current().delivery_window_hours or 4) * 60


def _late_orders():
    since = timezone.now() - timedelta(minutes=late_after_minutes())
    return PanelOrder.objects.filter(status__in=OPEN, created_at__lt=since)


@panel_admin_required
@require_safe
def entregas(request):
    """Entregas: the paid orders that have not left the store, by how they leave, oldest first.

    "Paid and not delivered" is `OPEN` (the statuses of the board before Entregado); each order
    carries the labels of the board and `is_late`, past the store's delivery window.
    """
    late_after = late_after_minutes()
    late_since = timezone.now() - timedelta(minutes=late_after)
    domicilio, recoger = [], []
    for order in PanelOrder.objects.filter(status__in=OPEN).order_by("created_at"):
        order = with_labels(order)
        order.is_late = order.created_at < late_since
        (domicilio if order.delivery_type == "delivery" else recoger).append(order)
    context = {"domicilio": domicilio, "recoger": recoger, "late_after_minutes": late_after}
    return render(request, "panel/entregas.html", context)


def _today_start():
    return timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)


def _productivity():
    paid = PanelOrder.objects.filter(status__in=BOARD_STATUSES)
    today = paid.filter(created_at__gte=_today_start())
    counts = {status: paid.filter(status=status).count() for status in BOARD_STATUSES}
    return {
        "avg_paid_to_ready_min": _avg_paid_to_ready(paid),
        "late_count": _late_orders().count(),
        "late_after_minutes": late_after_minutes(),
        "orders_today": today.count(),
        "delivered_today": today.filter(status="delivered").count(),
        "by_status": [
            {"status": status, "label": BOARD_LABELS[status], "count": counts[status]}
            for status in BOARD_STATUSES
        ],
    }


def _avg_paid_to_ready(paid):
    """Minutes from paid to ready (20261128000009 `ready_at`). A card order is born paid, so its
    paid moment is `created_at`; None when no order has reached ready yet."""
    spans = [
        (ready - created).total_seconds() / 60
        for created, ready in paid.filter(ready_at__isnull=False).values_list(
            "created_at", "ready_at"
        )
    ]
    return round(sum(spans) / len(spans)) if spans else None


def _agenda_today():
    """Today's paid orders still to hand over. Orders carry no scheduled time yet, so `at` is
    when the order was paid (it is born paid)."""
    orders = PanelOrder.objects.filter(status__in=OPEN, created_at__gte=_today_start()).order_by(
        "created_at"
    )
    return [
        {
            "at": timezone.localtime(order.created_at),
            "label": order.customer_name or str(order.pk)[:8],
            "kind": order.delivery_type,
            "order_url": reverse("ventas:pedido_detalle", args=[order.pk]),
        }
        for order in orders
    ]


def _suggestions():
    found = []
    for row in metrics.low_stock():
        found.append(
            {
                "kind": "low_stock",
                "title": f"Stock bajo: {row['name']}",
                "text": f"Quedan {row['stock']} {row['unit']}. Registra lo que llegue en Recibí.",
                "url": reverse("panel:inventario"),
            }
        )
    late = _late_orders().count()
    plural = "" if late == 1 else "s"
    if late:
        found.append(
            {
                "kind": "late",
                "title": f"{late} pedido{plural} atrasado{plural}",
                "text": f"Llevan {threshold_words(late_after_minutes())} pagados y sin entregar.",
                "url": reverse("orders:board"),
            }
        )
    since = timezone.now() - timedelta(days=SLOW_DAYS)
    sold = StockMovement.objects.filter(reason="sale", created_at__gte=since).values("product_id")
    idle = Product.objects.filter(is_active=True, stock__gt=0).exclude(pk__in=sold)
    names = list(idle.order_by("-stock", "name").values_list("name", flat=True)[:SLOW_LIMIT])
    if names:
        found.append(
            {
                "kind": "slow_mover",
                "title": f"Sin ventas en {SLOW_DAYS} días",
                "text": "Considera una promoción para: " + ", ".join(names) + ".",
                "url": reverse("panel:descuentos"),
            }
        )
    return found


def _section(template, build=None):
    @panel_admin_required
    @require_safe
    def view(request):
        context = {}
        if build is not None:
            try:
                context = build()
            except DatabaseError:
                context = {}  # the template draws its example cards
        return render(request, template, context)

    view.__name__ = template.rsplit("/", 1)[-1].removesuffix(".html")
    return view


TOP_CUSTOMERS = 20


def _loyalty():
    """The program as the panel shows it (20261128000010), in panel-ui's shape. Without its row
    (the migration not applied yet) the page keeps its example cards."""
    settings = LoyaltySettings.objects.filter(pk=True).first()
    if settings is None:
        return {}
    customers = LoyaltyCustomer.objects.order_by("-points", "full_name")
    return {
        "loyalty": {
            "settings": {
                "point_value_mxn": settings.point_value_mxn,
                "min_order_mxn": settings.min_order_mxn,
                "is_active": settings.is_active,
            },
            "tiers": [
                {
                    "id": tier.id,
                    "name": tier.name,
                    "min_spend_mxn": tier.min_spend_mxn,
                    "earn_pct": tier.earn_pct,
                }
                for tier in LoyaltyTier.objects.order_by("min_spend_mxn")
            ],
            "customers": [
                {
                    "user_id": c.user_id,
                    "full_name": c.full_name,
                    "points": c.points,
                    "lifetime_spend_mxn": c.lifetime_spend_mxn,
                    "tier_name": c.tier_name,
                }
                for c in customers[:TOP_CUSTOMERS]
            ],
            "stats": {
                "customers": customers.count(),
                "points_total": sum(customers.values_list("points", flat=True)),
            },
        }
    }


lealtad = _section("panel/lealtad.html", _loyalty)
asistente = _section("panel/asistente.html", lambda: {"suggestions": _suggestions()})
agenda = _section("panel/agenda.html", lambda: {"agenda_today": _agenda_today()})
productividad = _section("panel/productividad.html", lambda: {"productivity": _productivity()})


# The forms of Lealtad: plain POST through the doors of 20261128000010, back with a message.
def _decimal(value):
    from decimal import Decimal, InvalidOperation

    try:
        number = Decimal((value or "").strip())
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _loyalty_door(request, call, done):
    from django.contrib import messages
    from django.shortcuts import redirect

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
    return redirect("panel:lealtad")


def _refuse(request, text):
    from django.contrib import messages
    from django.shortcuts import redirect

    messages.error(request, text)
    return redirect("panel:lealtad")


@panel_admin_required
@require_POST
def lealtad_ajustes(request):
    value, minimum = (
        _decimal(request.POST.get("point_value_mxn")),
        _decimal(request.POST.get("min_order_mxn")),
    )
    if value is None or minimum is None:
        return _refuse(request, "Escribe el valor del punto y el mínimo en pesos.")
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
    spend, pct = (
        _decimal(request.POST.get("min_spend_mxn")),
        _decimal(request.POST.get("earn_pct")),
    )
    if spend is None or pct is None or (raw_id and tier_id is None):
        return _refuse(request, "Escribe el gasto mínimo y el porcentaje del nivel.")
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
        points = int((request.POST.get("points") or "").strip())
    except ValueError:
        return _refuse(request, "Elige un cliente y escribe los puntos (enteros).")
    note = (request.POST.get("note") or "").strip()
    if not note:
        return _refuse(request, "Escribe el motivo del ajuste de puntos.")
    return _loyalty_door(
        request,
        lambda gateway, staff: gateway.adjust_loyalty_points(user_id, points, note, staff),
        "Se ajustaron los puntos.",
    )
