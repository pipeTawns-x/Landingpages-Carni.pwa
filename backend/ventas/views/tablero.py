"""The dashboard of the panel: the home with the metrics (panel:inicio) and the orders board.

The metrics come from `panel_kpis`, one Postgres function, and from `panel.metrics` (the sales of
the last eight weeks, the margin of each product and the low stock), which reads the tables with
the ORM. The board moves an order with `set_order_status`. Django reads the orders, never writes
them.

The weekly chart is an SVG drawn on the server: the CSP of the panel admits no script and no
inline style, and the SVG presentation attributes (x, y, width, height) are allowed.
"""

import datetime
import uuid
from decimal import Decimal

from django.contrib import messages
from django.db import DatabaseError
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.timesince import timesince
from django.views.decorators.http import require_POST, require_safe

from panel import metrics as panel_metrics
from panel.access import PANEL_SESSION_KEY, panel_admin_required
from ventas import domain, services
from ventas.models import OrderPayment, PanelOrder, PaymentAlert, ShopSettings
from ventas.views.comun import stage_start, with_labels

WEEKDAYS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
RECENT_ORDERS = 6
# Rule 1: the panel only ever sees paid orders. "confirmed" is the status the webhook gives them.
BOARD_STATUSES = ("confirmed", "preparing", "ready", "out_for_delivery", "delivered")
BOARD_LABELS = {
    "confirmed": "Pagado",
    "preparing": "En preparación",
    "ready": "Listo",
    "out_for_delivery": "En camino",
    "delivered": "Entregado",
}
CLOSED_ON_BOARD = 20

# Geometry of the weekly chart, in SVG units of its viewBox.
CHART = {"width": 320, "height": 160, "top": 8, "base": 136, "gap": 8}


def _scale(value, top):
    """A value as a step from 0 to 10 of the largest one, for the classes of the bars."""
    return 0 if top <= 0 else round(value / top * 10)


def _home_metrics(kpis):
    days = [(day, Decimal(day["total"])) for day in kpis.get("serie_7d") or []]
    best_day = max((total for _, total in days), default=Decimal(0))
    top = kpis.get("top5") or []
    best_product = max((Decimal(row["ingreso"]) for row in top), default=Decimal(0))
    return {
        "ventas_hoy": kpis["ventas_hoy"],
        "pendientes": kpis["pendientes"],
        "ticket": kpis["ticket_promedio_30d"],
        "margen": kpis.get("margen_30d"),
        "semana": [
            {
                "label": WEEKDAYS[datetime.date.fromisoformat(day["dia"]).weekday()],
                "dia": day["dia"],
                "total": day["total"],
                # The step (0-10) the panel's `_step_h.html` partial draws; never a `v-` class.
                "bar_step": _scale(total, best_day),
            }
            for day, total in days
        ],
        "top5": [
            {
                **row,
                "width_step": _scale(Decimal(row["ingreso"]), best_product),
                # What is sold by the piece or the package has no kilos to show.
                "has_kilos": Decimal(str(row.get("kg") or 0)) > 0,
            }
            for row in top
        ],
        # The least sold products, same shape as top5; empty until `panel_kpis` gives them.
        "bottom5": kpis.get("bottom5") or [],
    }


def _week_bars(weeks):
    """Place one bar per week, scaled to the best week, with its label under the baseline."""
    best = max((week["total"] for week in weeks), default=Decimal("0"))
    slot = CHART["width"] / len(weeks)
    plot_height = CHART["base"] - CHART["top"]
    bar_width = round(slot - CHART["gap"], 1)
    bars = []
    for index, week in enumerate(weeks):
        height = 0.0 if best <= 0 else round(float(week["total"] / best) * plot_height, 1)
        x = round(index * slot + CHART["gap"] / 2, 1)
        bars.append(
            {
                **week,
                "x": x,
                "y": round(CHART["base"] - height, 1),
                "width": bar_width,
                "height": height,
                "label_x": round(x + bar_width / 2, 1),
                "is_current": index == len(weeks) - 1,
            }
        )
    return bars


def _trends(today):
    """The numbers of `panel.metrics` for the home: weeks, margins and low stock."""
    weeks = panel_metrics.weekly_sales(today)
    return {
        "weeks": _week_bars(weeks),
        "weeks_total": sum((week["total"] for week in weeks), Decimal("0")),
        "margins": panel_metrics.price_margins(),
        "without_cost": panel_metrics.products_without_cost(),
        "low_stock": panel_metrics.low_stock(),
        "low_stock_threshold": panel_metrics.LOW_STOCK_THRESHOLD,
    }


def home(request):
    """The home of the panel. Called by `panel.views.inicio`, which guards it.

    Each block fails on its own: no metrics when `panel_kpis` fails, no orders when the mirror
    fails, no trends when the tables of `panel.metrics` fail.
    """
    metrics = None
    try:
        metrics = _home_metrics(services.get_gateway().panel_kpis())
    except (services.GatewayError, services.GatewayUnavailable, KeyError, ValueError):
        metrics = None
    try:
        paid = PanelOrder.objects.filter(status__in=BOARD_STATUSES)
        recent = [with_labels(order) for order in paid[:RECENT_ORDERS]]
    except DatabaseError:
        recent = None
    try:
        trends = _trends(timezone.localdate())
    except DatabaseError:
        trends = None
    try:
        # F1: a customer charged without an order; the panel shows it until it is refunded.
        # The panel_payment_alerts SQL view holds open alerts only, so no filter is needed here.
        payment_alerts = list(PaymentAlert.objects.all())
    except DatabaseError:
        payment_alerts = []
    context = {
        "metrics": metrics,
        "recent": recent,
        "inicio": trends,
        "chart": CHART,
        "payment_alerts": payment_alerts,
    }
    return render(request, "ventas/inicio.html", context)


def late_after_minutes():
    """The board's late threshold: the store's delivery window (shop_settings), in minutes."""
    return (ShopSettings.current().delivery_window_hours or 4) * 60


def is_late(order, late_since):
    """A paid order still open past the delivery window. One rule for the board and Entregas."""
    return order.status != "delivered" and order.created_at < late_since


def today_start():
    """Midnight today in the time zone of the store (America/Mexico_City)."""
    return timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)


def _average_stage_label(open_orders):
    """How long the open orders have been in their stage, on average, in the largest unit only."""
    now = timezone.now()
    ages = [now - start for start in map(stage_start, open_orders) if start]
    if not ages:
        return None
    return timesince(now - sum(ages, datetime.timedelta()) / len(ages), now, depth=1)


@panel_admin_required
@require_safe
def tablero(request):
    """The orders board, "Hoy en la tienda": Pagado -> En preparación -> Listo -> En camino ->
    Entregado ("En camino" only for the orders that are delivered to the door).

    Rule 1: an order is born paid, so a pending row never shows. No card offers to cancel: a paid
    order is refunded through Stripe from its modal (rule 3). Delivered orders are the recent ones.
    """
    return _render_board(request)


def _render_board(request, status_code=200):
    """The board page; a refused move draws it again with the reason and a 409 or 422."""
    # Late: a paid order still open past the store's delivery window (shop_settings).
    late_after = late_after_minutes()
    late_since = timezone.now() - datetime.timedelta(minutes=late_after)
    columns = []
    for status in BOARD_STATUSES:
        orders = PanelOrder.objects.filter(status=status)
        if status == "delivered":
            orders = orders[:CLOSED_ON_BOARD]
        cards = []
        for order in orders:
            order = with_labels(order)
            order.moves = [(to, label) for to, label in order.moves if to != "cancelled"]
            order.is_late = is_late(order, late_since)
            cards.append(order)
        columns.append({"status": status, "label": BOARD_LABELS[status], "orders": cards})
    orders = [order for column in columns for order in column["orders"]]
    open_orders = [order for order in orders if order.status != "delivered"]
    context = {
        "columns": columns,
        "late_after_minutes": late_after,
        "late_count": sum(1 for order in orders if order.is_late),
        "open_count": len(open_orders),
        "today_count": PanelOrder.objects.filter(
            status__in=BOARD_STATUSES, created_at__gte=today_start()
        ).count(),
        "avg_stage_label": _average_stage_label(open_orders),
    }
    return render(request, "ventas/tablero.html", context, status=status_code)


ALREADY_THERE = "El pedido ya estaba en ese estado."


def _back(request):
    """Where a move returns to: the page it came from when it is of this site, else the board."""
    target = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(target)
    return redirect("orders:board")


def _refused_move(request, order, status):
    """Answer a move the stages do not allow, with nothing changed and the board drawn again.

    422 when the order's way of leaving the store is the reason (a pick-up order asked to be "En
    camino", a delivery order asked to skip it); 409 when no order can make that move from there.
    """
    mismatch = status in domain.allowed_moves(order.status, domain.other_type(order.delivery_type))
    messages.error(request, domain.message_for("invalid_transition"))
    return _render_board(request, 422 if mismatch else 409)


@panel_admin_required
@require_POST
def pedido_mover(request, pk):
    status = request.POST.get("status", "")
    if status not in domain.STATUS_LABELS:
        return HttpResponseBadRequest("Estado no válido.")
    if status == "cancelled" and OrderPayment.objects.filter(order_id=pk).exists():
        # Rule 3: a card-paid order is cancelled only by its refund (orders:reembolsar), so the
        # money goes back to the same card; the board never cancels it, not even a forged POST.
        messages.error(request, CARD_ORDER_CANCEL)
        return redirect("orders:board")
    order = PanelOrder.objects.filter(pk=pk).first()
    if order is not None:
        if order.status == status:
            # A second click on the same button: nothing to do, nothing to log, no points twice.
            messages.info(request, ALREADY_THERE)
            return _back(request)
        if status not in domain.allowed_moves(order.status, order.delivery_type):
            return _refused_move(request, order, status)
    try:
        services.get_gateway().set_order_status(pk, status, request.session.get(PANEL_SESSION_KEY))
    except services.GatewayError as error:
        messages.error(request, domain.message_for(error.code))
        if error.code == "invalid_transition":
            # The store locks the order and found it elsewhere: another clerk moved it first.
            return _render_board(request, 409)
    except services.GatewayUnavailable:
        messages.error(request, domain.UNAVAILABLE_MESSAGE)
    else:
        if status == "delivered":
            from ventas import loyalty

            loyalty.award(pk, request.session.get(PANEL_SESSION_KEY))
        messages.success(request, f"Pedido {str(pk)[:8]}: {domain.STATUS_LABELS[status].lower()}.")
    return _back(request)


CARD_ORDER_CANCEL = (
    "Un pedido pagado con tarjeta solo se cancela con su reembolso, desde el detalle del pedido."
)
REFUND_REFUSED = "No se pudo reembolsar: Stripe no aceptó la devolución. No se canceló el pedido."
REFUND_NEEDS_REASON = "Escribe el motivo del reembolso."


@panel_admin_required
@require_POST
def reembolsar(request):
    """Refund a paid order to the same card, from its modal (rule 3). The order id comes in the
    form, and only the panel admin reaches this view, so a customer gets the panel's redirect."""
    from ventas.payments import config
    from ventas.payments import refund as refunds

    try:
        order_id = uuid.UUID(request.POST.get("order", ""))
    except ValueError:
        messages.error(request, domain.ERROR_MESSAGES["order_not_found"])
        return redirect("orders:board")
    reason = request.POST.get("reason", "").strip()
    if not reason:
        messages.error(request, REFUND_NEEDS_REASON)
        return redirect("orders:board")
    try:
        done = refunds.refund_order(order_id, reason, request.session.get(PANEL_SESSION_KEY))
    except services.GatewayError as error:
        messages.error(request, domain.message_for(error.code))
    except (refunds.RefundFailed, config.PaymentsNotConfigured):
        messages.error(request, REFUND_REFUSED)
    except services.GatewayUnavailable:
        messages.error(request, domain.UNAVAILABLE_MESSAGE)
    else:
        if done.pending:
            messages.success(request, "Reembolso en proceso en Stripe. Va a la misma tarjeta.")
        else:
            if done.full and done.cancelled:
                what = "completo; el pedido quedó cancelado"
            else:
                what = "completo" if done.full else "parcial"
            messages.success(request, f"Reembolso {what}. Va a la misma tarjeta.")
    return redirect("orders:board")


CODE_RESULTS = {
    "ok": ("success", "Código correcto: pedido entregado."),
    "used": ("error", "Ese código ya se usó."),
    "locked": ("error", "El código se bloqueó tras 5 intentos. Vuelve a emitirlo."),
    "expired": ("error", "El código ya caducó. Vuelve a emitirlo."),
    "not_ready": ("error", "El pedido todavía no está listo."),
    "not_found": ("error", "Ese pedido no tiene código de entrega."),
}
CODE_WRONG = "Código incorrecto. Quedan {left} intentos."
CODES_PER_MINUTE = 30
# panel/messages.html marks these with data-code-result (the e2e reads it).
TAG = "code-result"


@panel_admin_required
@require_POST
def validar_codigo(request):
    """Validate the delivery code at the counter (§6.2): the order and its code together; five
    wrong tries lock it; a scanner may type the QR text. The code is never logged."""
    from ventas import delivery, throttle

    if throttle.too_many(request, "validar-codigo", CODES_PER_MINUTE):
        messages.error(request, domain.TOO_MANY_REQUESTS_MESSAGE, extra_tags=TAG)
        return redirect("orders:board")
    try:
        order_id = uuid.UUID(request.POST.get("order", ""))
    except ValueError:
        messages.error(request, domain.ERROR_MESSAGES["order_not_found"], extra_tags=TAG)
        return redirect("orders:board")
    try:
        outcome = delivery.redeem(
            order_id, request.POST.get("code", ""), request.session.get(PANEL_SESSION_KEY)
        )
    except services.GatewayError as error:
        messages.error(request, domain.message_for(error.code), extra_tags=TAG)
    except services.GatewayUnavailable:
        messages.error(request, domain.UNAVAILABLE_MESSAGE, extra_tags=TAG)
    else:
        result = outcome.get("result") if isinstance(outcome, dict) else None
        if result == "wrong":
            messages.error(
                request, CODE_WRONG.format(left=outcome.get("attempts_left", 0)), extra_tags=TAG
            )
        else:
            if result == "ok":
                from ventas import loyalty

                loyalty.award(order_id, request.session.get(PANEL_SESSION_KEY))
            level, text = CODE_RESULTS.get(result, ("error", domain.GENERIC_REFUSAL))
            (messages.success if level == "success" else messages.error)(
                request, text, extra_tags=TAG
            )
    return redirect("orders:board")
