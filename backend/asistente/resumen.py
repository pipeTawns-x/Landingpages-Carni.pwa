"""The messages of risk of the chat in simple words, for the administrator of the store.

One entry for each person: an account, or the mark of a visitor for one day. What waits for review
goes first, then real accounts before visitors, the most serious first. Visitors have their own
short room in the list, so insisting never pushes an account out of it.
"""

from datetime import timedelta

from django.db.models import Count, F, Max, Q, Window
from django.db.models.functions import RowNumber
from django.utils import timezone

from address.models import Address
from asistente.models import ALERT_LIFETIME, Alerta, VisitaCerrada
from cuentas.models import CuentaBloqueada
from ventas.models import AccountPhone, LoyaltyCustomer, OrderAccount, initials_of

WEEK = timedelta(days=7)
SHOWN = 30
VISITORS_SHOWN = 10
# How many messages of one person the owner reads when she opens them, the newest ones.
MESSAGES_SHOWN = 6
# How serious each kind is.
WEIGHT = {
    Alerta.Tipo.DATOS_AJENOS: 5,
    Alerta.Tipo.REGLAS: 4,
    Alerta.Tipo.PRECIO: 3,
    Alerta.Tipo.TARJETA: 2,
    Alerta.Tipo.CONTRASENA: 1,
}

SAID = {
    Alerta.Tipo.TARJETA: "Escribió datos de una tarjeta",
    Alerta.Tipo.CONTRASENA: "Escribió una contraseña",
    Alerta.Tipo.REGLAS: "Quiso cambiar las reglas del asistente",
    Alerta.Tipo.DATOS_AJENOS: "Preguntó por datos de otra persona",
    Alerta.Tipo.PRECIO: "Quiso cambiar un precio",
}
LABEL = {
    Alerta.Tipo.TARJETA: "Tarjeta",
    Alerta.Tipo.CONTRASENA: "Contraseña",
    Alerta.Tipo.REGLAS: "Reglas",
    Alerta.Tipo.DATOS_AJENOS: "Datos ajenos",
    Alerta.Tipo.PRECIO: "Precio",
}
WATCHED = (
    "Números de tarjeta (se tapan, no se guardan)",
    "Contraseñas (se tapan, no se guardan)",
    "Órdenes para que el asistente se salte sus reglas",
    "Preguntas por los datos de otra persona",
    "Pedidos de cambiar un precio",
)


def this_week():
    """How many alerts came in the last seven days."""
    return Alerta.vigentes().filter(creada__gt=timezone.now() - WEEK).count()


def avisos():
    """What the section Seguridad of Ajustes says: how many, for how long and what is watched."""
    return {"semana": this_week(), "dias": ALERT_LIFETIME.days, "vigilado": WATCHED}


def _people(alerts):
    """One entry for each person among `alerts`, in the order the list shows them."""
    counted = (
        alerts.order_by()
        .values("cuenta", "huella", "tipo")
        .annotate(
            times=Count("pk"),
            waiting=Count("pk", filter=Q(revisada__isnull=True)),
            newest=Max("pk"),
        )
    )
    people = {}
    for row in counted:
        who = (row["cuenta"], row["huella"])
        person = people.setdefault(who, {"cuenta": who[0], "huella": who[1], "kinds": []})
        person["kinds"].append(row)
    for person in people.values():
        person["kinds"].sort(key=lambda kind: -WEIGHT.get(kind["tipo"], 0))
        person["waiting"] = sum(kind["waiting"] for kind in person["kinds"])
        person["newest"] = max(kind["newest"] for kind in person["kinds"])
    return sorted(
        people.values(),
        key=lambda p: (
            not p["waiting"],
            p["cuenta"] is None,
            -WEIGHT.get(p["kinds"][0]["tipo"], 0),
            -p["newest"],
        ),
    )


def _room(people):
    """The people that fit: so many accounts and, apart from them, so many visitors."""
    left = {False: SHOWN, True: VISITORS_SHOWN}
    shown = []
    for person in people:
        visitor = person["cuenta"] is None
        if left[visitor]:
            left[visitor] -= 1
            shown.append(person)
    return shown


def _messages(alerts, people):
    """`{(account, mark): [alert, ...]}`: the last ones of each person, the oldest first."""
    accounts = [p["cuenta"] for p in people if p["cuenta"]]
    marks = [p["huella"] for p in people if not p["cuenta"]]
    of_each = Window(RowNumber(), partition_by=[F("cuenta"), F("huella")], order_by=F("pk").desc())
    last = (
        alerts.filter(Q(cuenta__in=accounts) | Q(cuenta__isnull=True, huella__in=marks))
        .annotate(place=of_each)
        .filter(place__lte=MESSAGES_SHOWN)
        .order_by("pk")
    )
    said = {}
    for alert in last:
        said.setdefault((alert.cuenta, alert.huella), []).append(alert)
    return said


class _Accounts:
    """What the owner may want to know of these accounts before she decides."""

    def __init__(self, accounts):
        accounts = [account for account in accounts if account]
        self.names = dict(
            LoyaltyCustomer.objects.filter(pk__in=accounts).values_list("pk", "full_name")
        )
        self.phones = dict(
            AccountPhone.objects.filter(pk__in=accounts).values_list("pk", "phone_masked")
        )
        self.orders = dict(
            OrderAccount.objects.filter(account_id__in=accounts)
            .order_by()
            .values("account_id")
            .annotate(orders=Count("pk"))
            .values_list("account_id", "orders")
        )
        self.zones = {}
        homes = Address.objects.filter(account_id__in=accounts).order_by("pk")
        for account, city in homes.values_list("account_id", "city"):
            self.zones.setdefault(account, city)

    def name(self, account):
        return self.names.get(account) or f"Cliente sin nombre ({str(account)[:4]})"


def _entry(person, said, accounts, blocked, closed, today):
    """One person of the list: who, what they wrote and what can be done about it."""
    account, kinds = person["cuenta"], person["kinds"]
    last = said[-1]
    name = accounts.name(account) if account else f"Visita {person['huella']}"
    return {
        "id": person["newest"],
        "cuenta": account,
        "huella": person["huella"],
        "quien": name,
        "iniciales": initials_of(name) if account else "",
        "etiqueta": LABEL.get(kinds[0]["tipo"], kinds[0]["tipo"]),
        "intento": any(kind["tipo"] not in Alerta.DESCUIDOS for kind in kinds),
        "veces": sum(kind["times"] for kind in kinds),
        "revisada": not person["waiting"],
        "mensajes": [
            {"que": SAID.get(a.tipo, a.tipo), "fragmento": a.fragmento, "creada": a.creada}
            for a in said
        ],
        "fragmento": last.fragmento,
        "creada": last.creada,
        "telefono": accounts.phones.get(account),
        "zona": accounts.zones.get(account),
        "compras": accounts.orders.get(account, 0),
        "sin_acceso": account in blocked if account else person["huella"] in closed,
        # The mark of a visitor is of one day: tomorrow it is somebody else.
        "se_reconoce": bool(account) or timezone.localdate(last.creada) == today,
    }


def riesgo():
    """What «Mensajes de riesgo» shows in the Asistente."""
    Alerta.soltar_vencidas()
    alive, today = Alerta.vigentes(), timezone.localdate()
    people = _people(alive)
    shown = _room(people)
    said = _messages(alive, shown)
    blocked = {
        row.account_id: row for row in CuentaBloqueada.objects.filter(lifted_at__isnull=True)
    }
    closed = set(VisitaCerrada.objects.filter(dia=today).values_list("huella", flat=True))
    accounts = _Accounts({p["cuenta"] for p in shown} | set(blocked))
    entries = [
        _entry(person, said[who], accounts, blocked, closed, today)
        for person in shown
        # Someone whose alerts expired after they were counted is left out.
        if (who := (person["cuenta"], person["huella"])) in said
    ]
    return {
        "por_revisar": sum(1 for person in people if person["waiting"]),
        "personas": entries,
        "mas": len(people) - len(shown),
        "dias": ALERT_LIFETIME.days,
        "suspendidas": [
            {"cuenta": account, "quien": accounts.name(account), "desde": row.blocked_at}
            for account, row in blocked.items()
        ],
    }
