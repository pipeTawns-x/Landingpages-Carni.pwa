"""The dashboard of the panel: the home, where everything of the store is seen at once
(panel:inicio), and the orders board.

The home reads one source for its sales, `ventas.views.grafica.sales_by_cut`: the card of today is
the last bar of its board, so the page cannot say two things about the same day. The open orders,
what needs a person and the shelves come from the ORM; `panel_kpis`, one Postgres function, gives
the margin and what the board shows without JavaScript. The board moves an order with
`set_order_status`: the row of the order is written only by the database functions. Around that
move Django keeps rows of its own, who dispatches the order and the points of a phone, and asks
Stripe for the refunds.

The bars are classes from 0 to 10 and the small ones of the card of today an SVG: the CSP of the
panel admits no inline script and no inline style. The board of the home is the island of the
sales page (src/ventas), over what the server already drew.
"""

import datetime
import logging
import uuid
from collections import Counter
from decimal import Decimal

from django.contrib import messages
from django.db import DatabaseError, transaction
from django.http import HttpResponseBadRequest
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.timesince import timesince
from django.views.decorators.http import require_POST, require_safe

from cuentas import equipo
from panel import metrics as panel_metrics
from panel.access import PANEL_SESSION_KEY, panel_admin_required
from ventas import (
    domain,
    historial,
    puntos_telefono,
    segundo_lote,
    services,
    temporalidades,
)
from ventas.models import (
    OrderAssignment,
    OrderPayment,
    OrderRefund,
    PanelOrder,
    PaymentAlert,
    assignees_for,
    claim_order,
    finish_order,
    initials_of,
    release_order,
)
from ventas.ventana import DeliveryWindow
from ventas.views import grafica
from ventas.views.comun import items_summary, stage_start, with_labels

logger = logging.getLogger(__name__)

WEEKDAYS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
# Five fit in a phone; beside the stock there is room for all of them.
RECENT_ORDERS = 7
# The sales the home reads on the server: enough for today, the same day of last week and what
# has been selling.
HOME_DAYS = 30
# Rule 1: the panel only ever sees paid orders. "confirmed" is the status the webhook gives them.
BOARD_STATUSES = domain.SALE_STATUSES
BOARD_LABELS = {status: domain.STATUS_LABELS[status] for status in BOARD_STATUSES}
# The name of a stage where a fifth of a tablet, or of a phone, is all there is.
SHORT_LABELS = {"preparing": "Preparar", "out_for_delivery": "Camino"}
CLOSED_ON_BOARD = 20

# The small bars of the card of today: seven days, the last one is today.
SPARK = {"width": 66, "height": 48, "bar": 6, "step": 10, "shortest": 3}
SPARK_WIDE = {"width": 330, "height": 72, "bar": 36, "step": 49, "shortest": 4}


def _scale(value, top):
    """A value as a step from 0 to 10 of the largest one, for the classes of the bars."""
    return 0 if top <= 0 else round(value / top * 10)


def _tone(total, best, *, is_today):
    """The color of the bar of a day: the best one, today (it has not ended) or neither."""
    if best > 0 and total == best:
        return "best"
    return "today" if is_today else ""


def _spark(totals, shape=SPARK):
    """One small bar per day, scaled to the best one; a day without sales keeps a stub."""
    best = max(totals, default=Decimal(0))
    bars = []
    for index, total in enumerate(totals):
        height = 0.0 if best <= 0 else round(float(total / best) * shape["height"], 1)
        height = max(height, shape["shortest"])
        bars.append(
            {
                "x": index * shape["step"],
                "y": round(shape["height"] - height, 1),
                "height": height,
                "round": round(min(shape["bar"], height) / 2, 1),
            }
        )
    return bars


def _with_kilos(row):
    """A product of `panel_kpis` and whether it has kilos: what is sold by the piece or the
    package has none to show."""
    return {**row, "has_kilos": Decimal(str(row.get("kg") or 0)) > 0}


def _home_metrics(kpis):
    """The margin of the month and, for a page without JavaScript, the week and the best sellers."""
    days = [(day, Decimal(day["total"])) for day in kpis.get("serie_7d") or []]
    best_day = max((total for _, total in days), default=Decimal(0))
    top = kpis.get("top5") or []
    best_product = max((Decimal(row["ingreso"]) for row in top), default=Decimal(0))
    return {
        "margen": kpis.get("margen_30d"),
        "semana": [
            {
                "label": WEEKDAYS[datetime.date.fromisoformat(day["dia"]).weekday()],
                "dia": day["dia"],
                "total": day["total"],
                # The step (0-10) the panel's `_step_h.html` partial draws; never a `v-` class.
                "bar_step": _scale(total, best_day),
                "tone": _tone(total, best_day, is_today=index == len(days) - 1),
            }
            for index, (day, total) in enumerate(days)
        ],
        "top5": [
            {**_with_kilos(row), "width_step": _scale(Decimal(row["ingreso"]), best_product)}
            for row in top
        ],
        "bottom5": [_with_kilos(row) for row in kpis.get("bottom5") or []],
    }


def _today_card(month):
    """What was sold today next to yesterday and to the same day of last week.

    `month` is the answer of the board, so the card is its last bar. The day has not ended: the
    card names the other two totals and turns neither into a percentage.
    """
    series = month["serie"]
    week = [Decimal(day["ingresos_mxn"]) for day in series[-7:]]
    return {
        "total": series[-1]["ingresos_mxn"],
        "pedidos": series[-1]["pedidos"],
        "ayer": series[-2]["ingresos_mxn"],
        "semana_pasada": series[-8]["ingresos_mxn"],
        "spark": _spark(week),
        "spark_wide": _spark(week, SPARK_WIDE),
    }


def _count(number, one, many):
    return f"{number} {one if number == 1 else many}"


def _order_link(orders):
    """Where one order is solved: its own page when it is the only one, the board otherwise."""
    if len(orders) == 1:
        return reverse("ventas:pedido_detalle", args=[orders[0]])
    return reverse("orders:board")


def _rate_is_stale():
    try:
        return services.get_gateway().current_fx()["status"] == "stale"
    except (services.GatewayError, services.GatewayUnavailable):
        return False


def _attention(late, unconfirmed, owed, shelves, payment_alerts):
    """What needs a person today, the most urgent first: what it is, why and where it is solved.

    `payment_alerts` is None when the charges without an order could not be read: that is said,
    because no news about them would look like good news.
    """
    entries = []

    def add(key, text, detail, href="", *, urgent=False):
        entries.append({"key": key, "text": text, "detail": detail, "href": href, "urgent": urgent})

    if payment_alerts is None:
        add(
            "charges",
            "No pude revisar los cobros sin pedido",
            "Vuelve a cargar la página. Si sigue igual, revísalos en Stripe.",
            urgent=True,
        )
    elif payment_alerts:
        text = _count(len(payment_alerts), "cobro sin pedido", "cobros sin pedido")
        add("charges", text, "El cliente pagó y su pedido no se creó", "#cobros", urgent=True)
    if late:
        text = _count(len(late), "pedido atrasado", "pedidos atrasados")
        add("late", text, "Ya pasó su hora de entrega", _order_link(late), urgent=True)
    refunds = {"failed": [], "requested": []}
    for status, order_id in OrderRefund.unsettled().values_list("status", "order_id"):
        refunds[status].append(order_id)
    if failed := refunds["failed"]:
        text = _count(len(failed), "reembolso no salió", "reembolsos no salieron")
        add(
            "refunds",
            text,
            "El dinero no ha regresado al cliente",
            _order_link(failed),
            urgent=True,
        )
    if unconfirmed:
        # The board does not show them and no total counts them: this is the only notice of them.
        text = _count(len(unconfirmed), "venta sin confirmar", "ventas sin confirmar")
        href = reverse("ventas:pedido_detalle", args=[unconfirmed[0]])
        detail = "No suma hasta que confirmes el pago"
        if len(unconfirmed) > 1:
            detail = "No suman hasta que confirmes el pago"
        add("unconfirmed", text, detail, href)
    if owed:
        text = _count(len(owed), "pedido espera un segundo lote", "pedidos esperan un segundo lote")
        add("owed", text, "Al cliente le falta producto por entregar", _order_link(owed))
    if shelves and shelves["selling"]:
        text = _count(
            len(shelves["selling"]), "corte que vendes se acaba", "cortes que vendes se acaban"
        )
        add("shelves", text, "Ya no hay o queda muy poco", "#se-acaba")
    if waiting := refunds["requested"]:
        text = _count(len(waiting), "reembolso en proceso", "reembolsos en proceso")
        add("refunding", text, "Stripe todavía no lo confirma", _order_link(waiting))
    if _rate_is_stale():
        add(
            "rate",
            "El tipo de cambio ya es viejo",
            "Tiene más de cuatro días. Ponlo al día para cobrar en dólares.",
            reverse("panel:ajustes"),
        )
    return entries


def _store_now(shelves, payment_alerts):
    """The orders that have not reached the customer, by stage, and what needs a person today."""
    window = DeliveryWindow.current()
    orders = list(PanelOrder.objects.filter(status__in=domain.OPEN_STATUSES))
    counts = Counter(order.status for order in orders)
    most = max(counts.values(), default=0)
    late = [order.pk for order in orders if window.is_late(order)]
    owed = [order.pk for order in orders if order.shortfalls]
    unconfirmed = PanelOrder.objects.filter(status="pending").order_by("created_at")
    return {
        "stages": [
            {
                "label": BOARD_LABELS[status],
                "count": counts[status],
                "step": _scale(counts[status], most),
            }
            for status in domain.OPEN_STATUSES
        ],
        "open": len(orders),
        "late": len(late),
        "attention": _attention(
            late, list(unconfirmed.values_list("pk", flat=True)), owed, shelves, payment_alerts
        ),
    }


def home(request):
    """The home of the panel. Called by `panel.views.inicio`, which guards it.

    Each block fails on its own, and says so: none of them turns a failure into a zero.
    """
    try:
        metrics = _home_metrics(services.get_gateway().panel_kpis())
    except (services.GatewayError, services.GatewayUnavailable, KeyError, ValueError):
        metrics = None
    try:
        # F1: a customer charged without an order; the panel shows it until it is refunded.
        # The panel_payment_alerts SQL view holds open alerts only, so no filter is needed here.
        payment_alerts = list(PaymentAlert.objects.all())
    except DatabaseError:
        payment_alerts = None
    try:
        month = grafica.sales_by_cut(timezone.localdate(), HOME_DAYS)
        today = _today_card(month)
        shelves = panel_metrics.shelves(month["cortes"])
        margins = {
            "rows": panel_metrics.price_margins(),
            "without_cost": panel_metrics.products_without_cost(),
        }
    except DatabaseError:
        today = shelves = margins = None
    try:
        now = _store_now(shelves, payment_alerts)
        recent = [
            with_labels(order)
            for order in PanelOrder.objects.filter(status__in=BOARD_STATUSES)[:RECENT_ORDERS]
        ]
    except DatabaseError:
        now = recent = None
    context = {
        "metrics": metrics,
        "hoy": today,
        "ahora": now,
        "estantes": shelves,
        "margenes": margins,
        "recent": recent,
        "spark": SPARK,
        "spark_wide": SPARK_WIDE,
        "payment_alerts": payment_alerts,
        # The island of the sales board: the same one, over the same address, as the sales page.
        "board": {"frame": temporalidades.DEFAULT, "frames": temporalidades.FRAMES},
        "chart_assets": grafica.chart_assets(),
    }
    return render(request, "ventas/inicio.html", context)


def today_start():
    """Midnight today in the time zone of the store (America/Mexico_City)."""
    return timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)


# A span goes in a narrow place; days and weeks are short enough as they are.
SHORT_UNITS = {"horas": "h", "hora": "h", "minutos": "min", "minuto": "min"}


def short_span(text):
    """A span of `timesince` for a card: «6 h», «23 min», «2 días»."""
    for word, short in SHORT_UNITS.items():
        text = text.replace(word, short)
    return text


def _average_stage_label(open_orders):
    """How long the open orders have been in their stage, on average, in the largest unit only."""
    now = timezone.now()
    ages = [now - start for start in map(stage_start, open_orders) if start]
    if not ages:
        return None
    return short_span(timesince(now - sum(ages, datetime.timedelta()) / len(ages), now, depth=1))


@panel_admin_required
@require_safe
def tablero(request):
    """The orders board, "Pedidos": Pagado -> En preparación -> Listo -> En camino ->
    Entregado ("En camino" only for the orders that are delivered to the door).

    Rule 1: only a paid order gets a card; one still unpaid (WhatsApp) waits in the notices of
    Inicio. No card cancels: a paid order is refunded from its modal (rule 3). Delivered: recent.
    """
    return _render_board(request)


KPI_DAYS = 7
# What each card's bars count. The orders keep no history of their statuses, so a past day cannot
# be replayed: a bar is the cohort of the orders created that day, read as they stand now.
KPI_COPY = {
    "abiertos": (
        "Abiertos",
        "Pagados y sin entregar",
        "Cada barra cuenta los pedidos pagados creados ese día que siguen abiertos (sin entregar).",
    ),
    "atrasados": (
        "Atrasados",
        "Ya pasó su hora de entrega",
        "Cada barra cuenta los pedidos creados ese día que siguen atrasados hoy.",
    ),
    "hoy": (
        "Hoy",
        "Pagados desde las 00:00",
        "Cada barra cuenta los pedidos pagados creados ese día, entregados o no.",
    ),
    "tiempo": (
        "Espera por paso",
        "Promedio de los pedidos abiertos",
        "Espera promedio de los pedidos abiertos en el paso en que están. Cada barra es la de los "
        "pedidos creados ese día.",
    ),
}


# The names that do not fit in a quarter of a phone.
KPI_SHORT = {"tiempo": "Espera"}


def _step(value, top):
    """A bar as a step from 0 to 10 of the best day; a day with something never reads as 0."""
    return 0 if value <= 0 or top <= 0 else max(1, round(value / top * 10))


def minutes_label(minutes):
    """A span as the staff says it: «23 min», «7 h», «1 h 20 min»."""
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{rest} min"
    return f"{hours} h" if not rest else f"{hours} h {rest} min"


def _day_series(window):
    """Four lists of seven values, oldest day first and today last, for the cards' bars.

    The day is the local day of the store (America/Mexico_City). One query reads the paid orders
    created in the window and groups them in Python by their local day.
    """
    today = timezone.localdate()
    days = [today - datetime.timedelta(days=n) for n in range(KPI_DAYS - 1, -1, -1)]
    first = timezone.make_aware(datetime.datetime.combine(days[0], datetime.time.min))
    cohorts = {day: [] for day in days}
    recent = PanelOrder.objects.filter(status__in=BOARD_STATUSES, created_at__gte=first)
    for order in recent.defer("lines", "delivery_address"):
        cohorts.get(timezone.localtime(order.created_at).date(), []).append(order)
    series = {key: [] for key in KPI_COPY}
    for day in days:
        orders = cohorts[day]
        open_orders = [order for order in orders if order.status != "delivered"]
        starts = [start for start in map(stage_start, open_orders) if start]
        ages = [(window.now - start).total_seconds() / 60 for start in starts]
        series["abiertos"].append(len(open_orders))
        series["atrasados"].append(sum(window.is_late(order) for order in orders))
        series["hoy"].append(len(orders))
        series["tiempo"].append(round(sum(ages) / len(ages)) if ages else 0)
    return days, series


def _kpi_cards(values, window):
    """The four numbers with their 7 bars. `values` are the headline numbers, already computed."""
    days, series = _day_series(window)
    cards = []
    for key, (title, description, definition) in KPI_COPY.items():
        counts = series[key]
        top = max(counts)
        bars = [
            {
                "day": day,
                "weekday": WEEKDAYS[day.weekday()],
                "value": count,
                "display": minutes_label(count) if key == "tiempo" else str(count),
                "step": _step(count, top),
                "is_today": day == days[-1],
            }
            for day, count in zip(days, counts, strict=True)
        ]
        value = values[key] or "—"
        series_text = ", ".join(f"{bar['weekday']} {bar['display']}" for bar in bars)
        cards.append(
            {
                "key": key,
                "title": title,
                "short": KPI_SHORT.get(key, title),
                "value": value,
                "description": description,
                "bars": bars,
                "alert": key == "atrasados" and values[key] != "0",
                "label": f"{title}: {value}. Últimos 7 días, de {bars[0]['weekday']} a hoy: "
                f"{series_text}. {definition}",
            }
        )
    return cards


def _flow():
    """The moves the domain allows, by how the order leaves the store and by status: the island
    draws its buttons from this and never decides a rule. A cancel is not offered on the board."""
    return {
        delivery_type: {
            status: [
                {"to": to, "label": domain.move_label(to, delivery_type)}
                for to in domain.allowed_moves(status, delivery_type)
                if to != "cancelled"
            ]
            for status in domain.STATUS_LABELS
        }
        for delivery_type in ("pickup", "delivery")
    }


def _board_data(request, columns):
    """What the React island reads from the page's `json_script` (strings and numbers only)."""
    cards = []
    for column in columns:
        orders = []
        for order in column["orders"]:
            assignee = order.assignee
            orders.append(
                {
                    "id": str(order.pk),
                    "folio": order.folio,
                    "folioDay": date_format(order.folio_day, "j b") if order.folio_day else "",
                    "customer": order.customer_name or "Sin nombre",
                    "total": str(order.total_mxn),
                    "summary": order.items_summary,
                    "channel": order.channel_label,
                    "deliveryType": order.delivery_type,
                    "deliveryLabel": order.delivery_label,
                    "status": order.status,
                    "statusLabel": order.status_label,
                    "secondBatch": bool(order.second_batch),
                    "late": order.is_late,
                    "promised": f"{timezone.localtime(order.promised_at):%d/%m, %H:%M}",
                    "paidAgo": order.paid_short,
                    "stageAgo": short_span(order.stage_ago),
                    "assignee": assignee
                    and {"name": assignee.staff_name, "initials": initials_of(assignee.staff_name)},
                    "createdAt": order.created_at.isoformat(),
                    "detailUrl": reverse("ventas:pedido_detalle", args=[order.pk]),
                    # An order with no move left (delivered) has no endpoint in the page at all.
                    "moveUrl": reverse("orders:mover", args=[order.pk]) if order.moves else "",
                }
            )
        cards.append(
            {
                "status": column["status"],
                "label": column["label"],
                "short": column["short"],
                "orders": orders,
            }
        )
    return {
        "csrfToken": get_token(request),
        "boardUrl": reverse("orders:board"),
        "columns": cards,
        "flow": _flow(),
    }


def _render_board(request, status_code=200):
    """The page of the orders; a refused move draws it again with the reason and a 409 or 422."""
    from panel import entregas  # it reads the rules of this module

    window = DeliveryWindow.current()
    # «Esperan mercancía»: the paid orders the stock cannot fill yet wait in their own
    # block, not on the kanban; one the stock now covers is not in `waiting` and so is drawn in
    # its column. Computed here, on every draw: nothing is written and no status changes.
    try:
        lot = segundo_lote.monitor()
    except DatabaseError:
        logger.exception("The second-lot monitor could not read the stock")
        lot = segundo_lote.Monitor()
    waiting_ids = lot.waiting_ids
    columns = []
    for status in BOARD_STATUSES:
        orders = PanelOrder.objects.filter(status=status)
        if waiting_ids and status == "confirmed":
            orders = orders.exclude(pk__in=waiting_ids)
        if status == "delivered":
            orders = orders[:CLOSED_ON_BOARD]
        orders = list(orders)
        try:
            assignees = assignees_for(order.pk for order in orders)
        except DatabaseError:
            assignees = {}
        cards = []
        for order in orders:
            order = with_labels(order)
            # Who is dispatching it (T5): None until someone moves it to "En preparación".
            order.assignee = assignees.get(order.pk)
            order.assignee_initials = (
                initials_of(order.assignee.staff_name) if order.assignee else ""
            )
            order.moves = [(to, label) for to, label in order.moves if to != "cancelled"]
            order.is_late = window.is_late(order)
            order.items_summary = items_summary(order.lines)
            order.paid_short = short_span(order.paid_ago)
            order.stage_short = short_span(order.stage_ago or order.paid_ago)
            order.amounts = historial.amounts(order)
            order.address = historial.address_of(order)
            order.promised_at = window.promised_at(order.created_at)
            cards.append(order)
        columns.append(
            {
                "status": status,
                "label": BOARD_LABELS[status],
                "short": SHORT_LABELS.get(status, BOARD_LABELS[status]),
                "orders": cards,
            }
        )
    # The ones that wait for stock are open orders too, only drawn apart.
    open_orders = [row.order for row in lot.waiting]
    for order in open_orders:
        order.is_late = window.is_late(order)
    open_orders += [
        order for column in columns for order in column["orders"] if column["status"] != "delivered"
    ]
    late_count = sum(order.is_late for order in open_orders)
    today_count = PanelOrder.objects.filter(
        status__in=BOARD_STATUSES, created_at__gte=today_start()
    ).count()
    avg_stage_label = _average_stage_label(open_orders)
    headline = {
        "abiertos": str(len(open_orders)),
        "atrasados": str(late_count),
        "hoy": str(today_count),
        "tiempo": avg_stage_label,
    }
    kpis = _kpi_cards(headline, window)
    context = {
        "entregas": entregas.page_context(),
        "history": historial.history(request.GET),
        "columns": columns,
        "late_after_hours": window.hours,
        "late_count": late_count,
        "open_count": len(open_orders),
        "today_count": today_count,
        "avg_stage_label": avg_stage_label,
        "kpis": kpis,
        "board": _board_data(request, columns),
        "second_lot": lot.waiting,
        "equipo": list(equipo.activos()),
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
            # A reversal of points that failed the first time is tried again here.
            puntos_telefono.settle_phone_points(
                pk, status, staff_ref=request.session.get(PANEL_SESSION_KEY)
            )
            return _back(request)
        if status != "cancelled" and _refund_under_way(pk):
            messages.error(request, REFUND_UNDER_WAY)
            return _render_board(request, 409)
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
        _track_dispatch(request, pk, status, order)
        puntos_telefono.settle_phone_points(
            pk, status, staff_ref=request.session.get(PANEL_SESSION_KEY)
        )
        if status == "delivered":
            from ventas import loyalty

            loyalty.award(pk, request.session.get(PANEL_SESSION_KEY))
        said = domain.status_label(status, order.delivery_type if order else "").lower()
        messages.success(request, f"Pedido {order.folio if order else str(pk)[:8]}: {said}.")
    return _back(request)


REFUND_UNDER_WAY = (
    "El reembolso de este pedido sigue en proceso: no se puede avanzar hasta que se resuelva."
)


def _refund_under_way(order_id):
    """Money going back to the customer: the meat does not leave meanwhile."""
    return OrderRefund.objects.filter(order_id=order_id, status="requested").exists()


def _track_dispatch(request, pk, status, order):
    """Record who dispatches the order, after the store accepted the move (T5 contract).

    "En preparación" claims it for the signed-in staff, "Listo" or "Entregado" finishes it, and a
    move back to before preparation or a cancel releases it. A failure here is logged and never
    hides or undoes the move, which is already done in the store.
    """
    staff = request.session.get(PANEL_SESSION_KEY)
    try:
        with transaction.atomic():
            if status == "preparing":
                if staff and order is not None:
                    kilos = sum(
                        (Decimal(line.get("quantity_kg") or 0) for line in order.lines), Decimal(0)
                    )
                    # The session holds the Supabase user id only: a name only if the user has one.
                    name = (
                        request.user.get_full_name().strip()
                        if request.user.is_authenticated
                        else ""
                    )
                    claim_order(
                        pk, staff, staff_name=name, lines_count=len(order.lines), kilos=kilos
                    )
                    # Chosen beforehand from the ticket: the dispatch counts from this move.
                    if order.status == "confirmed":
                        OrderAssignment.objects.filter(
                            order_id=pk, finished_at__isnull=True
                        ).update(started_at=timezone.now())
            elif status in ("ready", "delivered"):
                finish_order(pk)
            elif status in ("cancelled", "pending", "confirmed"):
                release_order(pk)
    except Exception:
        logger.exception("Could not record the dispatch of order %s (move to %s)", pk, status)


CARD_ORDER_CANCEL = (
    "Un pedido pagado con tarjeta solo se cancela con su reembolso, desde el detalle del pedido."
)
REFUND_REFUSED = "No se pudo reembolsar: Stripe no aceptó la devolución y el pedido sigue igual."
REFUND_NEEDS_REASON = "Escribe el motivo del reembolso."
POINTS_SPENT = "La cuenta ya había gastado {} de esos puntos: se quitó lo que quedaba."
POINTS_KEPT = "No se pudieron quitar los puntos de ese pedido. Quítalos a mano en Clientes."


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
            if done.points_spent is None:
                messages.warning(request, POINTS_KEPT)
            elif done.points_spent:
                messages.warning(request, POINTS_SPENT.format(done.points_spent))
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
    if _refund_under_way(order_id):
        messages.error(request, REFUND_UNDER_WAY, extra_tags=TAG)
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
