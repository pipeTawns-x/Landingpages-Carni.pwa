"""The sample accounts of the example store (`config.settings_preview`): Ana and Carla buy, and
Beto buys and also works there. They exist in no other database, and only `config.urls_preview`
and the settings of the example store use what is written here."""

import uuid
from datetime import timedelta
from decimal import Decimal
from typing import NamedTuple

from django.conf import settings
from django.db import connection, models
from django.http import Http404
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from cuentas import equipo
from cuentas.models import Trabajador
from cuentas.sesion import abrir_sesion
from panel.access import get_or_create_panel_user_by_id
from panel.models import Profile
from ventas.models import AccountPhone, LoyaltyCustomer, OrderAccount, PanelOrder
from ventas.puntos_telefono import AccountMatch


class Cuenta(NamedTuple):
    account_id: uuid.UUID
    name: str
    email: str
    phone_masked: str
    product: str
    kilos: str
    works: bool = False


def _cuenta(number, name, phone_masked, product, kilos, works=False):
    account_id = uuid.UUID(f"00000000-0000-4000-8000-{number:012d}")
    email = f"{name.split()[0].lower()}@ejemplo.test"
    return Cuenta(account_id, name, email, phone_masked, product, kilos, works)


CUENTAS = {
    "ana": _cuenta(1, "Ana Montes", "********01", "Arrachera", "0.750"),
    "carla": _cuenta(2, "Carla Villar", "********02", "Rib Eye", "1.000"),
    "beto": _cuenta(3, "Beto Salas", "********03", "New York Strip", "0.500", works=True),
}


def por_telefono(phone) -> AccountMatch | None:
    """The sample account with this invented phone, as `find_account_by_phone` answers it."""
    for number, cuenta in enumerate(CUENTAS.values(), start=1):
        if phone == f"44400000{number:02d}":
            masked = " ".join(f"{word[0]}***" for word in cuenta.name.split())
            return AccountMatch(cuenta.account_id, masked)
    return None


def _save(row):
    """The mirrors of Supabase refuse `save()`; the example database stands in for it."""
    models.Model.save(row, force_insert=True)


def sembrar_cuentas(line):
    """Write the sample accounts and one purchase of each, once. Who works there gets an order.

    `line(name, kilos)` makes the line of a product of the catalogue at its real price.
    """
    for number, cuenta in enumerate(CUENTAS.values(), start=1):
        if Profile.objects.filter(pk=cuenta.account_id).exists():
            continue
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO profiles (id, role) VALUES (%s, %s)",
                [cuenta.account_id.hex, "customer"],
            )
        _save(LoyaltyCustomer(user_id=cuenta.account_id, full_name=cuenta.name, points=10))
        _save(AccountPhone(account_id=cuenta.account_id, phone_masked=cuenta.phone_masked))
        order_id = uuid.uuid5(cuenta.account_id, "compra")
        created = timezone.now() - timedelta(days=number, hours=2)
        bought = line(cuenta.product, cuenta.kilos)
        _save(
            PanelOrder(
                order_id=order_id,
                status="delivered",
                channel="web",
                customer_name=cuenta.name,
                customer_phone=f"+52 444 000 00{number:02d}",
                delivery_type="pickup",
                delivery_address={},
                notes="",
                payment_method="card",
                currency="MXN",
                total_mxn=Decimal(bought["subtotal"]),
                created_at=created,
                updated_at=created,
                lines=[bought],
            )
        )
        _save(OrderAccount(order_id=order_id, account_id=cuenta.account_id))
        if cuenta.works:
            worker = Trabajador.objects.create(
                account_id=cuenta.account_id, name=cuenta.name.split()[0]
            )
            paid = PanelOrder.objects.filter(status="confirmed").order_by("created_at").first()
            if paid is not None:
                equipo.asignar(paid, worker)


def cuentas_de_ejemplo(request):
    """Context processor of the example store: the buttons of its `/acceso/`."""
    return {"cuentas_de_ejemplo": CUENTAS}


@require_POST
def entrar(request):
    """Open the session of a sample account with one click: there is no Supabase to ask."""
    cuenta = CUENTAS.get(request.POST.get("cuenta", ""))
    if cuenta is None or not getattr(settings, "CARNI_PREVIEW", False):
        raise Http404
    abrir_sesion(request, get_or_create_panel_user_by_id(cuenta.account_id, cuenta.email))
    return redirect("ventas:catalogo")
