"""Whose turn it is: how the paid orders reach the people who prepare them.

The owner chooses one of two ways in Trabajadores (`ModoDeAsignacion`):

- automatic: the oldest order nobody has goes to whoever has been free the longest, and the next
  one waits for the first who finishes. With four orders and three people, the fourth is for
  whoever ends first, so who works faster prepares more.
- each one takes theirs: everybody who is free sees the orders nobody has, and the fastest one
  keeps it (`cuentas.tablero.mover`).

Either way an order has one owner: `OrderAssignment.order_id` is unique, and the database decides.

It is a rule and not a model of AI: the same orders and the same people always give the same
answer. There is no clock behind it: it runs when a board is read, every twenty seconds while
somebody looks at it, and when an order moves.
"""

import logging
from datetime import timedelta

from django.db import DatabaseError, transaction
from django.db.models import Max
from django.utils import timezone

from cuentas.models import ModoDeAsignacion, Trabajador
from ventas import avance, segundo_lote
from ventas.models import OrderAssignment, PanelOrder, take_order

logger = logging.getLogger(__name__)

# A phone asleep in a pocket does not ask for the board: for this long the person is still here.
HERE = timedelta(minutes=15)
# How often a board that keeps asking is written down.
NOTED_EVERY = timedelta(seconds=30)


def automatico() -> bool:
    mode = ModoDeAsignacion.objects.first()
    return mode.automatic if mode else True


def poner_modo(automatic: bool, who: str) -> None:
    ModoDeAsignacion.objects.update_or_create(
        pk=1, defaults={"automatic": automatic, "changed_by": who[:100]}
    )


def esta_aqui(worker: Trabajador) -> bool:
    return worker.seen_at is not None and timezone.now() - worker.seen_at < HERE


def anotar_llegada(worker: Trabajador) -> None:
    """The board of this person asked for something: they are here, and since when."""
    now = timezone.now()
    if not esta_aqui(worker):
        worker.connected_at = now
    elif now - worker.seen_at < NOTED_EVERY:
        return
    worker.seen_at = now
    worker.save(update_fields=["connected_at", "seen_at"])


def _workable(*statuses):
    """The orders in those stages, without the ones a refund stops: they would hold the line."""
    return PanelOrder.objects.filter(status__in=statuses).exclude(pk__in=avance.refunds_under_way())


def sin_dueno():
    """The paid orders nobody has and the stock can fill, the oldest first."""
    taken = OrderAssignment.objects.filter(released_at__isnull=True).values("order_id")
    orders = _workable("confirmed").exclude(pk__in=taken)
    try:
        waiting = segundo_lote.monitor().waiting_ids
    except DatabaseError:
        logger.exception("The second-lot monitor could not read the stock")
        waiting = set()
    if waiting:
        orders = orders.exclude(pk__in=waiting)
    return orders.order_by("created_at", "order_id")


def _free(team):
    """Who has nothing in hand, the one who has waited the longest first."""
    people = {str(worker.account_id): worker for worker in team}
    theirs = OrderAssignment.objects.filter(staff_ref__in=people, released_at__isnull=True)
    unfinished = _workable("confirmed", "preparing").values("order_id")
    busy = set(theirs.filter(order_id__in=unfinished).values_list("staff_ref", flat=True))
    finished = dict(
        theirs.order_by()
        .values("staff_ref")
        .annotate(last=Max("finished_at"))
        .values_list("staff_ref", "last")
    )

    def waiting_since(account):
        worker = people[account]
        arrived = worker.connected_at or worker.seen_at
        return max(arrived, finished.get(account) or arrived), worker.pk

    return [people[account] for account in sorted(set(people) - busy, key=waiting_since)]


def _take_back(team) -> None:
    """What the store dealt to someone who left without starting it goes to the others."""
    here = [str(worker.account_id) for worker in team]
    not_started = PanelOrder.objects.filter(status="confirmed").values("order_id")
    OrderAssignment.objects.filter(
        automatic=True, released_at__isnull=True, order_id__in=not_started
    ).exclude(staff_ref__in=here).update(released_at=timezone.now())


def repartir() -> None:
    """Deal the orders nobody has among who is here and free, one for each person."""
    ModoDeAsignacion.objects.get_or_create(pk=1)
    with transaction.atomic():
        # One dealer at a time: two boards that ask at once would deal two orders to one person.
        if not ModoDeAsignacion.objects.select_for_update().get(pk=1).automatic:
            return
        team = list(
            Trabajador.objects.filter(
                is_active=True, delivers=False, seen_at__gt=timezone.now() - HERE
            )
        )
        if not team:
            return
        _take_back(team)
        free = _free(team)
        for worker, order in zip(free, sin_dueno()[: len(free)], strict=False):
            take_order(
                order.pk,
                str(worker.account_id),
                staff_name=worker.name,
                lines_count=len(order.lines),
                kilos=avance.kilos_of(order),
                automatic=True,
            )
