"""Who works in the store, as the admin keeps it in Trabajadores."""

from decimal import Decimal

from django.conf import settings
from django.utils import timezone
from django.utils.module_loading import import_string

from cuentas.models import Trabajador
from ventas.models import OrderAssignment, PanelOrder
from ventas.puntos_telefono import AccountMatch, find_verified_account_by_phone


def buscar(phone: str) -> AccountMatch | None:
    """The web account that proved these ten digits with a code, its name masked, or None.

    Anyone can write any phone in their profile, so a written one is not enough to give a job.
    """
    # The example store has no Postgres door: its settings name the one of its sample accounts.
    door = getattr(settings, "ACCOUNT_BY_PHONE", None)
    return import_string(door)(phone) if door else find_verified_account_by_phone(phone)


def activos():
    return Trabajador.objects.filter(is_active=True).order_by("name", "pk")


def agregar(account_id, name: str) -> Trabajador:
    """Add the account to the team, or bring back the row of someone who had left."""
    worker, _created = Trabajador.objects.update_or_create(
        account_id=account_id, defaults={"name": name, "is_active": True}
    )
    return worker


# An order can change hands while it is being prepared, not after.
PREPARING_STATUSES = ("confirmed", "preparing")


def asignar(order, worker: Trabajador) -> None:
    """Give `order` to `worker`, on the assignment the board already keeps (`OrderAssignment`)."""
    staff_ref = str(worker.account_id)
    kilos = sum((Decimal(line.get("quantity_kg") or 0) for line in order.lines), Decimal(0))
    row, created = OrderAssignment.objects.get_or_create(
        order_id=order.pk,
        defaults={
            "staff_ref": staff_ref,
            "staff_name": worker.name,
            "lines_count": len(order.lines),
            "kilos": kilos,
        },
    )
    if not created and (row.staff_ref != staff_ref or row.released_at):
        row.staff_ref, row.staff_name, row.automatic = staff_ref, worker.name, False
        row.started_at, row.finished_at, row.released_at = timezone.now(), None, None
        row.save(
            update_fields=[
                "staff_ref",
                "staff_name",
                "automatic",
                "started_at",
                "finished_at",
                "released_at",
            ]
        )


def quitar(pk) -> Trabajador | None:
    """Take someone off the team. Their row stays: orders they prepared still name them."""
    worker = activos().filter(pk=pk).first()
    if worker is not None:
        worker.is_active = worker.delivers = False
        worker.delivers_since = None
        worker.save(update_fields=["is_active", "delivers", "delivers_since"])
        _let_go(worker)
    return worker


def _orders_of(worker, status):
    given = OrderAssignment.objects.filter(
        staff_ref=str(worker.account_id), released_at__isnull=True, finished_at__isnull=True
    ).values("order_id")
    return PanelOrder.objects.filter(pk__in=given, status=status)


def _let_go(worker) -> None:
    """What they took and did not start goes back to the rest of the team."""
    waiting = list(_orders_of(worker, "confirmed").values_list("pk", flat=True))
    OrderAssignment.objects.filter(order_id__in=waiting).update(released_at=timezone.now())


def poner_reparto(pk, delivers: bool) -> tuple[Trabajador, int] | None:
    """Turn the switch of someone: from now on they deliver, or they prepare again.

    Also answers how many orders they still have half prepared: those stay theirs to finish.
    """
    worker = activos().filter(pk=pk).first()
    if worker is None:
        return None
    if worker.delivers != delivers:
        worker.delivers = delivers
        worker.delivers_since = timezone.now() if delivers else None
        worker.save(update_fields=["delivers", "delivers_since"])
        if delivers:
            _let_go(worker)
    return worker, _orders_of(worker, "preparing").count()
