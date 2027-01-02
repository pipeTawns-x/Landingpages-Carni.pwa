"""The board of whoever works in the store: the orders they see and the moves that are theirs.

Everybody prepares. Whoever the owner switches on (`Trabajador.delivers`) delivers instead, and
their board changes with the switch. The stages are the ones of the panel; this module only says
which of them belong to each person:

    who prepares    tomado -> en preparación -> listo (para recoger, or para envío)
    who delivers    listo para ruta -> en ruta -> entregado

Nobody sees what another person has, and no order says how much it cost. How an order reaches who
prepares it, dealt out or taken by hand, is `cuentas.turnos`.
"""

import re
from typing import NamedTuple

from django.db.models import Q
from django.utils import timezone
from django.utils.formats import date_format

from cuentas import turnos
from cuentas.models import Trabajador
from ventas import avance, delivery, domain, services
from ventas.historial import address_of
from ventas.models import (
    DeliveryCode,
    OrderAssignment,
    OrderPayment,
    OrderRoute,
    PanelOrder,
    release_route,
    take_order,
    take_route,
)
from ventas.ventana import DeliveryWindow
from ventas.views.comun import items_summary, with_labels

# Paid, and already in somebody's hands. The store has no status for it: it is the assignment.
TAKEN = "taken"
DELIVERED_SHOWN = 20


class Columna(NamedTuple):
    id: str
    titulo: str
    corto: str


COLUMNAS = {
    "carnicero": (
        Columna(TAKEN, "Tomado", "Tomado"),
        Columna("preparing", "En preparación", "Preparar"),
        Columna("ready", "Listo", "Listo"),
    ),
    "repartidor": (
        Columna("ready", "Listo para ruta", "Listos"),
        Columna("out_for_delivery", "En ruta", "En ruta"),
        Columna("delivered", "Entregado", "Entregados"),
    ),
}
BUTTONS = {
    TAKEN: "Tomar pedido",
    "preparing": "Empezar a preparar",
    "out_for_delivery": "Salir a entregar",
    "delivered": "Entregar",
}
CODE_RESULTS = {
    "used": "Ese código ya se usó.",
    "locked": "El código se bloqueó tras 5 intentos. Avisa a la tienda.",
    "expired": "El código ya venció. Avisa a la tienda.",
    "not_ready": "Ese pedido todavía no va en camino.",
    "not_found": "Ese pedido no tiene código. Avisa a la tienda.",
}
CODE_WRONG = "Código incorrecto. Quedan {left} intentos."
NOT_YOURS = "Ese paso no te toca."
NOT_BY_HAND = "Los pedidos te llegan solos: termina uno y te toca el siguiente."


class Negado(Exception):
    """A move that is not made: the status of the answer and the reason, for the person."""

    def __init__(self, status: int, text: str):
        super().__init__(text)
        self.status, self.text = status, text


# A phone somebody wrote inside the note: ten digits or more, with the usual separators.
PHONE_IN_NOTE = re.compile(r"\+?\d(?:[ ().-]*\d){9,}")


def _note(worker, order, on_the_road):
    """What the customer asked for, which may say where they live or their phone.

    Who carries the order reads it whole; who prepares it, without the phone; and whoever is still
    choosing which one to take to its door does not read it.
    """
    if on_the_road:
        return order.customer_note
    if worker.delivers and order.status not in ("confirmed", "preparing"):
        return ""
    return PHONE_IN_NOTE.sub("(teléfono)", order.customer_note)


def masked(phone):
    """The last two digits of a ten-digit phone, or None."""
    digits = re.sub(r"\D", "", phone or "")
    return f"********{digits[-2:]}" if len(digits) >= 10 else None


def _given(worker):
    """The orders this person prepares, or prepared."""
    return OrderAssignment.objects.filter(
        staff_ref=str(worker.account_id), released_at__isnull=True
    ).values("order_id")


def _carried(worker):
    """The orders this person takes to a door, or took."""
    return OrderRoute.objects.filter(staff_ref=str(worker.account_id), released_at__isnull=True)


def _without_courier():
    """On the road in nobody's name: the panel sent it out, or who carried it left the team."""
    taken = OrderRoute.objects.filter(released_at__isnull=True).values("order_id")
    return PanelOrder.objects.filter(status="out_for_delivery").exclude(pk__in=taken)


def _next_step(worker, order, *, free=False, carried=False):
    """The one move this person makes next with the order, or None."""
    if order.status == "confirmed":
        return TAKEN if free else "preparing"
    if order.status == "preparing":
        return "ready"
    if carried and order.status == "out_for_delivery":
        return "delivered"
    leaves = order.status in ("ready", "out_for_delivery") and order.delivery_type == "delivery"
    return "out_for_delivery" if leaves and worker.delivers else None


def _card(worker, order, window, codes, *, free=False, carried=False):
    order = with_labels(order)
    step = _next_step(worker, order, free=free, carried=carried)
    # The door and the phone, only for who is on the way to it and only until it is delivered.
    on_the_road = carried and order.status == "out_for_delivery"
    return {
        "id": str(order.pk),
        "folio": order.folio,
        "dia": date_format(order.folio_day, "j b") if order.folio_day else "",
        "estado": domain.status_label(order.status, order.delivery_type),
        "articulos": [text for line in order.lines if (text := items_summary([line]))],
        "nota": _note(worker, order, on_the_road),
        "entrega": timezone.localtime(window.promised_at(order.created_at)).isoformat(),
        "atrasado": order.status != "delivered" and window.is_late(order),
        "tipo": order.delivery_type,
        "telefono": order.customer_phone if on_the_road else masked(order.customer_phone),
        "direccion": address_of(order) if on_the_road else "",
        "mueve": step
        and {"a": step, "texto": BUTTONS.get(step) or domain.move_label(step, order.delivery_type)},
        "pide_codigo": on_the_road and order.pk in codes,
    }


def tablero_de(worker: Trabajador) -> dict:
    """Everything the board of this person draws."""
    window, automatic = DeliveryWindow.current(), turnos.automatico()
    oldest = ("created_at", "order_id")
    given = PanelOrder.objects.filter(pk__in=_given(worker)).order_by(*oldest)
    carried = PanelOrder.objects.filter(pk__in=_carried(worker).values("order_id"))
    on_the_road = list(carried.filter(status="out_for_delivery").order_by(*oldest))
    codes = set(
        DeliveryCode.objects.filter(
            pk__in=[order.pk for order in on_the_road], used_at__isnull=True
        ).values_list("pk", flat=True)
    )

    def cards(orders, **how):
        return [_card(worker, order, window, codes, **how) for order in orders]

    if worker.delivers:
        midnight = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
        today = _carried(worker).filter(delivered_at__gte=midnight).values("order_id")
        done = PanelOrder.objects.filter(pk__in=today, status="delivered")
        ready = PanelOrder.objects.filter(
            Q(status="ready", delivery_type="delivery") | Q(pk__in=_without_courier())
        )
        orders = {
            "ready": cards(ready.order_by(*oldest)),
            "out_for_delivery": cards(on_the_road, carried=True),
            "delivered": cards(done.order_by("-updated_at")[:DELIVERED_SHOWN]),
        }
        new, line = [], 0
        left = cards(given.filter(status__in=("confirmed", "preparing")))
    else:
        orders = {
            TAKEN: cards(given.filter(status="confirmed")),
            "preparing": cards(given.filter(status="preparing")),
            "ready": cards(given.filter(status="ready")),
        }
        unowned = turnos.sin_dueno()
        new = [] if automatic else cards(unowned, free=True)
        line = unowned.count() if automatic else 0
        left = cards(on_the_road, carried=True)
    return {
        "papel": worker.role,
        "nombre": worker.name,
        # Out of hours a board keeps neither the screen on nor the page behind asking.
        "abierta": window.is_open,
        "columnas": [column._asdict() for column in COLUMNAS[worker.role]],
        "pedidos": orders,
        "modo": "automatico" if automatic else "libre",
        # What arrived and nobody has taken yet; who delivers takes from «Listo para ruta».
        "nuevos": new,
        # Dealt out by the store, they only see how many wait for the next one who finishes.
        "en_fila": line,
        # What they had in hand when the switch changed: nobody else would finish it.
        "pendientes": left,
    }


def mover(worker: Trabajador, order_id, to: str, code: str = "") -> None:
    """Move an order to `to` in the name of this person, or raise `Negado` with the reason."""
    order = PanelOrder.objects.filter(pk=order_id).first()
    if order is None:
        raise Negado(404, "No lo encontramos.")
    staff = str(worker.account_id)
    assignment = OrderAssignment.objects.filter(order_id=order.pk, released_at__isnull=True).first()
    carried = _carried(worker).filter(order_id=order.pk).exists()
    free = assignment is None and order.status == "confirmed"
    if order.status in ("confirmed", "preparing"):
        if assignment is not None and assignment.staff_ref != staff:
            raise Negado(409, f"Ya lo tomó {assignment.staff_name or 'otra persona'}.")
        if assignment is None and (worker.delivers or not free):
            raise Negado(404, "No lo encontramos.")
    elif order.status == "ready":
        mine = assignment is not None and assignment.staff_ref == staff
        if not mine and not (worker.delivers and order.delivery_type == "delivery"):
            raise Negado(404, "No lo encontramos.")
    elif not carried and not (worker.delivers and _without_courier().filter(pk=order.pk).exists()):
        raise Negado(404, "No lo encontramos.")

    if free and turnos.automatico():
        raise Negado(409, NOT_BY_HAND)
    step = _next_step(worker, order, free=free, carried=carried)
    # A free order can be dropped straight on «En preparación»: it is taken on the way.
    if to != step and not (free and to == "preparing"):
        raise Negado(422, NOT_YOURS)
    if avance.refund_under_way(order.pk):
        raise Negado(409, avance.REFUND_UNDER_WAY)
    if free:
        row = take_order(
            order.pk,
            staff,
            staff_name=worker.name,
            lines_count=len(order.lines),
            kilos=avance.kilos_of(order),
        )
        if row.staff_ref != staff:
            raise Negado(409, f"Ya lo tomó {row.staff_name or 'otra persona'}.")
        if to == TAKEN:
            return
    try:
        if to == "out_for_delivery":
            _leave(worker, order)
        elif to == "delivered":
            _hand_over(worker, order, code)
        else:
            avance.advance(order.pk, to, staff=staff, name=worker.name, order=order)
    except services.GatewayError as error:
        moved = error.code in ("invalid_transition", "refund_under_way")
        raise Negado(409 if moved else 422, domain.message_for(error.code)) from None
    except services.GatewayUnavailable:
        raise Negado(503, domain.UNAVAILABLE_MESSAGE) from None


def _leave(worker, order) -> None:
    """Take the route first: two people who leave at once cannot both carry the order."""
    staff = str(worker.account_id)
    route = take_route(order.pk, staff, staff_name=worker.name)
    if route.staff_ref != staff:
        raise Negado(409, f"Ya salió con él {route.staff_name or 'otra persona'}.")
    if order.status == "out_for_delivery":
        # It was already on the road: only the name of who carries it was missing.
        return
    try:
        avance.advance(order.pk, "out_for_delivery", staff=staff, name=worker.name, order=order)
    except (services.GatewayError, services.GatewayUnavailable):
        # Pressed twice, or sent out from the panel at that moment: it did leave, and with them.
        if not PanelOrder.objects.filter(pk=order.pk, status="out_for_delivery").exists():
            release_route(order.pk)
        raise


def _hand_over(worker, order, code) -> None:
    """Deliver. Paid online, only against the code of the customer: five wrong tries lock it, in
    the database. One paid at the counter has no code."""
    staff = str(worker.account_id)
    if not DeliveryCode.objects.filter(pk=order.pk).exists():
        if OrderPayment.objects.filter(order_id=order.pk).exists():
            # Its code could not be issued: the owner closes it from the panel.
            raise Negado(422, CODE_RESULTS["not_found"])
        avance.advance(order.pk, "delivered", staff=staff, name=worker.name, order=order)
        return
    if delivery.read_code(code) is None:
        raise Negado(422, "Escribe los 6 números del código de la clienta.")
    outcome = delivery.redeem(order.pk, code, staff)
    result = outcome.get("result")
    if result == "wrong":
        raise Negado(422, CODE_WRONG.format(left=outcome.get("attempts_left", 0)))
    if result != "ok":
        raise Negado(422, CODE_RESULTS.get(result, domain.GENERIC_REFUSAL))
    avance.settle(order.pk, "delivered", staff=staff)
