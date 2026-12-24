"""Entregas: the read-only numbers of the deliveries of Pedidos (the section #entregas).

Everything here reads the paid orders of the mirror (`PanelOrder`); nothing is written. The cards
reuse `ventas.views.comun.with_labels` and `ventas.ventana.DeliveryWindow`, so the stage names and
the late rule are the ones of the board. The summary only states what the data supports: orders
per day, how they leave, how many were delivered and, for the delivered ones, how long they took
(`updated_at` of a delivered order is its last change, the delivery).
"""

from datetime import timedelta

from django.utils import timezone

from ventas.domain import OPEN_STATUSES
from ventas.historial import address_of
from ventas.models import PanelOrder
from ventas.ventana import DeliveryWindow
from ventas.views.comun import items_summary, with_labels
from ventas.views.tablero import BOARD_STATUSES, today_start

DAYS = 7
FIRST_HOUR, LAST_HOUR = 8, 20

# Geometry of the 7-day bars in a tile and of the hourly chart, in SVG units of their viewBox.
SPARK = {"width": 68, "height": 24, "bar": 8, "gap": 2, "top": 2}
HOURLY = {"slot": 24, "bar": 18, "height": 120, "top": 6, "base": 100}


def initials(name):
    """Up to two capital letters of a name; "?" when there is no name."""
    letters = [word[0] for word in (name or "").split() if word[:1].isalpha()]
    return "".join(letters[:2]).upper() or "?"


def open_groups(window=None):
    """The open paid orders, oldest first, as (home delivery, pickup, late count)."""
    window = window or DeliveryWindow.current()
    home, pickup = [], []
    for order in PanelOrder.objects.filter(status__in=OPEN_STATUSES).order_by("created_at"):
        order = with_labels(order)
        order.is_late = window.is_late(order)
        order.initials = initials(order.customer_name)
        order.items_summary = items_summary(order.lines)
        order.address = address_of(order)
        order.promised_at = window.promised_at(order.created_at)
        order.pickup_ready = order.status == "ready"
        (home if order.delivery_type == "delivery" else pickup).append(order)
    late = sum(1 for order in (*home, *pickup) if order.is_late)
    return home, pickup, late


def _bars(values, today_index=DAYS - 1):
    """The 7 values as bars of a tile: oldest first, the last one is today."""
    peak = max(values, default=0)
    room = SPARK["height"] - SPARK["top"]
    bars = []
    for index, value in enumerate(values):
        height = max(1, round(value / peak * room)) if peak and value else 1
        bars.append(
            {
                "value": value,
                "today": index == today_index,
                "x": index * (SPARK["bar"] + SPARK["gap"]),
                "y": SPARK["height"] - height,
                "h": height,
                "zero": not value,
            }
        )
    return bars


def _tile(key, label, value, detail, values):
    return {"key": key, "label": label, "value": value, "detail": detail, "bars": _bars(values)}


def _plural(count, one, many):
    return f"{count} {one if count == 1 else many}"


def summary(pending, window):
    """The tiles of the day with their 7-day bars, and the hourly chart of the week."""
    start = today_start()
    first_day = (start - timedelta(days=DAYS - 1)).date()
    days = [first_day + timedelta(days=i) for i in range(DAYS)]
    totals = dict.fromkeys(days, 0)
    home = dict(totals)
    pickup = dict(totals)
    delivered = dict(totals)
    on_time = dict(totals)
    minutes = []
    hours = dict.fromkeys(range(FIRST_HOUR, LAST_HOUR + 1), 0)

    rows = PanelOrder.objects.filter(
        status__in=BOARD_STATUSES, created_at__gte=start - timedelta(days=DAYS - 1)
    ).values_list("created_at", "delivery_type")
    for created_at, delivery_type in rows:
        created = timezone.localtime(created_at)
        if created.date() in totals:
            totals[created.date()] += 1
            (home if delivery_type == "delivery" else pickup)[created.date()] += 1
        hours[created.hour] = hours.get(created.hour, 0) + 1
    # A delivery counts on the day it happened, whenever the order was placed.
    delivered_rows = PanelOrder.objects.filter(
        status="delivered", updated_at__gte=start - timedelta(days=DAYS - 1)
    ).values_list("created_at", "updated_at")
    for created_at, updated_at in delivered_rows:
        day = timezone.localtime(updated_at).date()
        if day not in delivered:
            continue
        delivered[day] += 1
        minutes.append((updated_at - created_at).total_seconds() / 60)
        if updated_at <= window.promised_at(created_at):
            on_time[day] += 1

    today = days[-1]
    share = round(100 * sum(on_time.values()) / len(minutes)) if minutes else None
    if minutes:
        detail = f"Tiempo medio: {round(sum(minutes) / len(minutes))} min · 7 días"
    else:
        detail = "Aún sin entregas esta semana"
    per_day_share = [
        round(100 * on_time[day] / delivered[day]) if delivered[day] else 0 for day in days
    ]
    tiles = [
        _tile(
            "hoy",
            "Pedidos de hoy",
            str(totals[today]),
            f"{len(pending)} sin entregar",
            [totals[day] for day in days],
        ),
        _tile(
            "domicilio",
            "A domicilio",
            str(home[today]),
            f"{sum(home.values())} en 7 días",
            [home[day] for day in days],
        ),
        _tile(
            "recoger",
            "Para recoger",
            str(pickup[today]),
            f"{sum(pickup.values())} en 7 días",
            [pickup[day] for day in days],
        ),
        _tile(
            "entregados",
            "Entregados hoy",
            str(delivered[today]),
            f"{_plural(len(pending), 'pendiente', 'pendientes')} por entregar",
            [delivered[day] for day in days],
        ),
        _tile(
            "a_tiempo",
            "Entregas a tiempo",
            f"{share}%" if share is not None else "—",
            detail,
            per_day_share,
        ),
    ]
    return {"tiles": tiles, "hours": _hourly(hours), "peak": _peak(hours)}


def _peak(hours):
    best = max(hours.values(), default=0)
    if not best:
        return None
    hour = min(h for h, count in hours.items() if count == best)
    return {"hour": hour, "count": best, "label": f"{hour:02d}:00"}


def _hourly(hours):
    ordered = sorted(hours)
    peak = max(hours.values(), default=0)
    room = HOURLY["base"] - HOURLY["top"]
    items = []
    for index, hour in enumerate(ordered):
        count = hours[hour]
        height = max(1, round(count / peak * room)) if peak and count else 1
        items.append(
            {
                "hour": hour,
                "label": f"{hour:02d}:00",
                "count": count,
                "x": index * HOURLY["slot"] + (HOURLY["slot"] - HOURLY["bar"]) // 2,
                "label_x": index * HOURLY["slot"] + HOURLY["slot"] // 2,
                "y": HOURLY["base"] - height,
                "h": height,
                "is_peak": bool(peak) and count == peak,
                "zero": not count,
            }
        )
    return items


def page_context():
    """The whole context of the section: the groups, the late count, the summary and the chart."""
    window = DeliveryWindow.current()
    home, pickup, late = open_groups(window)
    context = {
        "domicilio": home,
        "recoger": pickup,
        "late_count": late,
        "summary": summary([*home, *pickup], window),
    }
    context["chart_width"] = len(context["summary"]["hours"]) * HOURLY["slot"]
    context["chart_height"] = HOURLY["height"]
    return context
