"""What the administrator needs to know about the team: the page Trabajadores.

Per collaborator, their share of the orders of the window, the active orders, the ones delivered
today, the late ones and the average preparation time (`collaborator_ranking`); and why orders are
stuck or not being prepared. It reads the open orders with the rules of the board and writes
nothing. Eduardo, 2026-12-11: «por qué no se están preparando pedidos, por qué hay pedidos
atrasados»; 2026-12-22: «necesitamos monitorear … y eso sí es una vista».
"""

import datetime
import logging

from django.db import DatabaseError
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.timesince import timesince

from cuentas import equipo, turnos
from ventas import domain, segundo_lote
from ventas.models import (
    OrderAssignment,
    OrderRoute,
    PanelOrder,
    assignees_for,
    collaborator_ranking,
    initials_of,
)
from ventas.ventana import DeliveryWindow
from ventas.views.comun import with_labels
from ventas.views.tablero import minutes_label, today_start

logger = logging.getLogger(__name__)

# The windows of the ranking, in local days of the store: key -> (label, days back from today).
WINDOWS = {"hoy": ("Hoy", 0), "7d": ("7 días", 6), "30d": ("30 días", 29)}
RANK_STEPS = 20
PREPARATION_DAYS = 30
UNCLAIMED = ("confirmed", "paid")
HANDOFF = ("ready", "out_for_delivery")


def _count(n, singular, plural=None):
    return f"{n} {singular if n == 1 else plural or singular + 's'}"


def delivered_today_by_collaborator(since):
    """`{staff_ref: n}`: the orders each person dispatched that are delivered since `since`."""
    delivered = PanelOrder.objects.filter(status="delivered", updated_at__gte=since).values(
        "order_id"
    )
    rows = (
        OrderAssignment.objects.filter(order_id__in=delivered)
        .order_by()
        .values("staff_ref")
        .annotate(n=Count("id"))
    )
    return {row["staff_ref"]: row["n"] for row in rows}


def average_preparation_minutes(since):
    """Minutes from paid to ready, averaged over the orders that reached Listo since `since`.

    A card order is born paid, so its paid moment is `created_at`; `ready_at` is filled by a
    trigger the first time the order is ready. None when no order reached Listo in the period.
    """
    spans = [
        (ready - created).total_seconds() / 60
        for created, ready in PanelOrder.objects.filter(
            ready_at__isnull=False, ready_at__gte=since
        ).values_list("created_at", "ready_at")
    ]
    return round(sum(spans) / len(spans)) if spans else None


def figures(orders, delivered_today):
    """`{staff_ref: {"active", "late", "delivered_today"}}` from the orders of the board.

    `active` is what the person holds in preparation now; `late` is any order they dispatched that
    is still open past the store's window (in preparation, ready or on the road).
    """
    by_ref = {}
    for order in orders:
        assignee = getattr(order, "assignee", None)
        if assignee is None or order.status == "delivered":
            continue
        row = by_ref.setdefault(assignee.staff_ref, {"active": 0, "late": 0})
        if assignee.finished_at is None:
            row["active"] += 1
        if order.is_late:
            row["late"] += 1
    for ref, n in delivered_today.items():
        by_ref.setdefault(ref, {"active": 0, "late": 0})["delivered_today"] = n
    for row in by_ref.values():
        row.setdefault("delivered_today", 0)
    return by_ref


def stuck_reasons(orders, waiting_lot, *, automatic=False, somebody=True):
    """The reasons orders are not moving, most useful first. Empty when nothing is stuck.

    Each reason is `{"key", "text", "detail", "orders"}`; `orders` are the short ids involved.
    `automatic` says the store deals the orders out, and `somebody` that there is who to deal to.
    """
    now = timezone.now()
    open_orders = [order for order in orders if order.status != "delivered"]
    unclaimed = [
        o for o in open_orders if o.status in UNCLAIMED and getattr(o, "assignee", None) is None
    ]
    reasons = []
    if unclaimed:
        oldest = min(unclaimed, key=lambda o: o.created_at)
        late = sum(1 for o in unclaimed if o.is_late)
        detail = f"El más antiguo espera hace {timesince(oldest.created_at, now, depth=1)}."
        if late:
            detail += f" {_count(late, 'está atrasado', 'están atrasados')}."
        text = "Nadie ha tomado " + _count(len(unclaimed), "pedido pagado", "pedidos pagados")
        if automatic:
            text = _count(len(unclaimed), "pedido pagado espera", "pedidos pagados esperan")
            text += " su turno"
            detail += (
                " Le toca al primero que se desocupe."
                if somebody
                else " Nadie de los que preparan está conectado."
            )
        reasons.append(
            {
                "key": "sin-tomar",
                "text": text,
                "detail": detail,
                "orders": [o.folio for o in unclaimed],
            }
        )
        preparing = [o for o in open_orders if o.status == "preparing"]
        if not preparing:
            reasons.append(
                {
                    "key": "nadie-despachando",
                    "text": "Nadie está despachando ahora",
                    "detail": "Hay pedidos pagados y ninguno está en preparación.",
                    "orders": [],
                }
            )
    holders = {}
    for order in open_orders:
        assignee = getattr(order, "assignee", None)
        if assignee is not None and order.is_late and order.status == "preparing":
            holders.setdefault(assignee.staff_name or "Sin nombre", []).append(order.folio)
    for name, ids in holders.items():
        reasons.append(
            {
                "key": "lento",
                "text": f"{name} lleva "
                + _count(len(ids), "pedido atrasado", "pedidos atrasados")
                + " en preparación",
                "detail": (
                    "Pasó más tiempo del que promete la tienda."
                    if len(ids) == 1
                    else "Pasaron más tiempo del que promete la tienda."
                ),
                "orders": ids,
            }
        )
    handoff = [o for o in open_orders if o.status in HANDOFF and o.is_late]
    if handoff:
        reasons.append(
            {
                "key": "sin-entregar",
                "text": f"{_count(len(handoff), 'pedido listo', 'pedidos listos')} sin entregar",
                "detail": (
                    "Está preparado y sigue esperando al cliente o al repartidor."
                    if len(handoff) == 1
                    else "Están preparados y siguen esperando al cliente o al repartidor."
                ),
                "orders": [o.folio for o in handoff],
            }
        )
    if waiting_lot:
        reasons.append(
            {
                "key": "segundo-lote",
                "text": f"{_count(waiting_lot, 'pedido espera', 'pedidos esperan')} mercancía",
                "detail": (
                    "Se vendió sin stock. Está en Pedidos, en «Esperan mercancía»."
                    if waiting_lot == 1
                    else "Se vendieron sin stock. Están en Pedidos, en «Esperan mercancía»."
                ),
                "orders": [],
            }
        )
    return reasons


def ranking(window):
    """The people of the team for one of `WINDOWS`, from the most orders to the fewest.

    The bar of a person is their share of the orders the team finished in the window, so the bars
    and the percentages read the same and add up to 100 %.
    """
    since = today_start() - datetime.timedelta(days=WINDOWS[window][1])
    people = collaborator_ranking(since)
    total = sum(person.orders for person in people)
    return [
        {
            "rank": person,
            "name": person.name or "Sin nombre",
            "percent": round(person.orders * 100 / total) if total else 0,
            "step": max(1, round(person.orders / total * RANK_STEPS)) if person.orders else 0,
            "avg_label": "—"
            if person.avg_seconds is None
            else minutes_label(round(person.avg_seconds / 60)),
        }
        for person in people
    ]


def carried_by_person(since):
    """`{staff_ref: {"road": n, "done": n}}`: on the way to a door now, and delivered since then."""
    live = OrderRoute.objects.filter(released_at__isnull=True)
    rows = (
        live.filter(Q(delivered_at__isnull=True) | Q(delivered_at__gte=since))
        .order_by()
        .values("staff_ref")
        .annotate(
            road=Count("id", filter=Q(delivered_at__isnull=True)),
            done=Count("id", filter=Q(delivered_at__isnull=False)),
        )
    )
    return {row["staff_ref"]: {"road": row["road"], "done": row["done"]} for row in rows}


def people(rows, team, carried):
    """One line for each person: the whole team, with orders or not, and whoever dispatched some
    without being in it (the owner herself, or someone who left). The most orders go first."""
    nothing = {"active": 0, "late": 0, "delivered_today": 0}
    workers = {str(worker.account_id): worker for worker in equipo.activos()}
    ranked = {row["rank"].staff_ref: row for row in rows}
    lines = []
    for ref in (*ranked, *(ref for ref in workers if ref not in ranked)):
        row, worker = ranked.get(ref), workers.get(ref)
        name = (worker.name if worker else row["name"]) or "Sin nombre"
        lines.append(
            {
                "name": name,
                "initials": initials_of(name),
                "worker": worker,
                "here": bool(worker) and turnos.esta_aqui(worker),
                "orders": row["rank"].orders if row else 0,
                "lines": row["rank"].lines if row else 0,
                "kilos": row["rank"].kilos if row else 0,
                "percent": row["percent"] if row else 0,
                "step": row["step"] if row else 0,
                "avg_label": row["avg_label"] if row else "—",
                "figures": team.get(ref, nothing),
                "carried": carried.get(ref, {"road": 0, "done": 0}),
            }
        )
    return lines


def _open_orders():
    """Every open order, the ones that wait for stock included, as the board reads them."""
    window = DeliveryWindow.current()
    orders = [
        with_labels(order) for order in PanelOrder.objects.filter(status__in=domain.OPEN_STATUSES)
    ]
    taken = assignees_for(order.pk for order in orders)
    for order in orders:
        order.assignee = taken.get(order.pk)
        order.is_late = window.is_late(order)
    return orders


def _or(default, read, *args):
    """What `read` returns, or `default` when the store cannot be read: one number that fails
    never takes the page down."""
    try:
        return read(*args)
    except DatabaseError:
        logger.exception("Trabajadores could not read %s", read.__name__)
        return default


def page_context(query):
    """The whole page for the GET parameter `ventana` (one that is not in `WINDOWS` is today)."""
    window = query.get("ventana")
    window = window if window in WINDOWS else "hoy"
    today = today_start()
    lot = _or(segundo_lote.Monitor(), segundo_lote.monitor)
    orders = _or([], _open_orders)
    # Nobody can prepare what the store does not have: it is no one's fault that it waits.
    ready_to_work = [order for order in orders if order.pk not in lot.waiting_ids]
    delivered_today = _or({}, delivered_today_by_collaborator, today)
    preparation = _or(
        None,
        average_preparation_minutes,
        today - datetime.timedelta(days=PREPARATION_DAYS - 1),
    )
    rows = _or([], ranking, window)
    team = figures(orders, delivered_today)
    lines = _or([], people, rows, team, _or({}, carried_by_person, today))
    automatic = _or(True, turnos.automatico)
    preparing = [line for line in lines if line["here"] and not line["worker"].delivers]
    return {
        "people": lines,
        "automatic": automatic,
        "delivering": [
            line["name"] for line in lines if line["worker"] and line["worker"].delivers
        ],
        "ventanas": [
            {"key": key, "label": label, "active": key == window}
            for key, (label, _) in WINDOWS.items()
        ],
        "team_avg_prep": "—" if preparation is None else minutes_label(preparation),
        "team_delivered_today": sum(delivered_today.values()),
        "in_progress": sum(1 for order in orders if order.status == "preparing"),
        "late_count": sum(order.is_late for order in orders),
        "stuck_reasons": stuck_reasons(
            ready_to_work, len(lot.waiting), automatic=automatic, somebody=bool(preparing)
        ),
    }
