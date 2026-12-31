"""The sample accounts of the example store (`config.settings_preview`): Ana and Carla buy, and
Beto, Marta and Luis buy and also work there. They exist in no other database, and only
`config.urls_preview` and the settings of the example store use what is written here."""

import uuid
from datetime import timedelta
from decimal import Decimal
from typing import NamedTuple

from django.conf import settings
from django.db import connection, models
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from config import login_de_ejemplo
from cuentas import bloqueo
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
    delivers: bool = False


def _cuenta(number, name, phone_masked, product, kilos, **does):
    account_id = uuid.UUID(f"00000000-0000-4000-8000-{number:012d}")
    email = f"{name.split()[0].lower()}@ejemplo.test"
    return Cuenta(account_id, name, email, phone_masked, product, kilos, **does)


CUENTAS = {
    "ana": _cuenta(1, "Ana Montes", "********01", "Arrachera", "0.750"),
    "carla": _cuenta(2, "Carla Villar", "********02", "Rib Eye", "1.000"),
    "beto": _cuenta(3, "Beto Salas", "********03", "New York Strip", "0.500", works=True),
    "luis": _cuenta(
        4, "Luis Mora", "********04", "Chuleta de Cerdo", "0.800", works=True, delivers=True
    ),
    "marta": _cuenta(
        6, "Marta Salinas", "********06", "Molida de Res Especial", "0.500", works=True
    ),
}
# The rest of the team: the panel shows them, and they have no button to sign in.
EQUIPO = {uuid.UUID("00000000-0000-4000-8000-000000000005"): "Ana Ruiz"}


def por_telefono(phone) -> AccountMatch | None:
    """The account with this phone, as `find_verified_account_by_phone` answers it.

    A sample one by its invented phone, or one that signed up in this computer and typed the code.
    """
    found = next(
        (
            (cuenta.account_id, cuenta.name)
            for cuenta in CUENTAS.values()
            if phone == f"44400000{cuenta.phone_masked[-2:]}"
        ),
        None,
    )
    if found is None and getattr(settings, "CARNI_LOGIN_SERVICE", ""):
        found = login_de_ejemplo.cuenta_verificada(phone)
    if found is None or not found[1].strip():
        return None
    account_id, name = found
    return AccountMatch(account_id, " ".join(f"{word[0]}***" for word in name.split()))


def _save(row):
    """The mirrors of Supabase refuse `save()`; the example database stands in for it."""
    models.Model.save(row, force_insert=True)


def sembrar_cuentas(line):
    """Write the sample accounts and one purchase of each, once, and put who works there to work.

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
                customer_phone=f"+52 444 000 00{cuenta.phone_masked[-2:]}",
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
            Trabajador.objects.create(
                account_id=cuenta.account_id,
                name=cuenta.name,
                delivers=cuenta.delivers,
                delivers_since=timezone.now() if cuenta.delivers else None,
            )
    for account_id, name in EQUIPO.items():
        Trabajador.objects.get_or_create(account_id=account_id, defaults={"name": name})


def cuentas_de_ejemplo(request):
    """Context processor of the example store: the buttons of its `/acceso/`."""
    return {"cuentas_de_ejemplo": CUENTAS}


@require_POST
def entrar(request):
    """Open the session of a sample account with one click: there is no Supabase to ask."""
    cuenta = CUENTAS.get(request.POST.get("cuenta", ""))
    if cuenta is None or not getattr(settings, "CARNI_PREVIEW", False):
        raise Http404
    if bloqueo.esta_bloqueada(cuenta.account_id):
        return redirect(f"{reverse('ventas:acceso')}?suspendida=1")
    abrir_sesion(request, get_or_create_panel_user_by_id(cuenta.account_id, cuenta.email))
    return redirect("ventas:catalogo")
