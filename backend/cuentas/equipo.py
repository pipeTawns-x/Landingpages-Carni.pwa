"""Who works in the store, as the admin keeps it in Ajustes → Equipo."""

from decimal import Decimal

from django.conf import settings
from django.utils import timezone
from django.utils.module_loading import import_string

from cuentas.models import Trabajador
from ventas.models import OrderAssignment
from ventas.puntos_telefono import AccountMatch, find_account_by_phone


def buscar(phone: str) -> AccountMatch | None:
    """The web account registered with these ten digits, its name masked, or None."""
    # The example store has no Postgres door: its settings name the one of its sample accounts.
    door = getattr(settings, "ACCOUNT_BY_PHONE", None)
    return import_string(door)(phone) if door else find_account_by_phone(phone)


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
        row.staff_ref, row.staff_name = staff_ref, worker.name
        row.started_at, row.finished_at, row.released_at = timezone.now(), None, None
        row.save(
            update_fields=["staff_ref", "staff_name", "started_at", "finished_at", "released_at"]
        )


def quitar(pk) -> Trabajador | None:
    """Take someone off the team. Their row stays: orders they prepared still name them."""
    worker = activos().filter(pk=pk).first()
    if worker is not None:
        worker.is_active = False
        worker.save(update_fields=["is_active"])
    return worker
