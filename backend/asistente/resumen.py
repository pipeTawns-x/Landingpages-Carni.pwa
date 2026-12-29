"""The alerts of the chat in simple words, for the administrator of the store.

One row for each person: an account, or the mark of a visitor for one day. What waits for review
goes first, then real accounts before visitors, the most serious first. Visitors have their own
short room in the list, so insisting never pushes an account out of it.
"""

from datetime import timedelta

from django.db import DatabaseError
from django.db.models import Count, Max, Q
from django.utils import timezone

from asistente.models import ALERT_LIFETIME, Alerta
from ventas.models import LoyaltyCustomer

WEEK = timedelta(days=7)
SHOWN = 30
VISITORS_SHOWN = 10
# How serious each kind is, inside its group.
WEIGHT = {
    Alerta.Tipo.DATOS_AJENOS: 3,
    Alerta.Tipo.REGLAS: 2,
    Alerta.Tipo.PRECIO: 1,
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


def _names(accounts):
    try:
        found = LoyaltyCustomer.objects.filter(user_id__in=accounts)
        return {c.user_id: c.full_name for c in found if c.full_name}
    except DatabaseError:
        return {}


def _who(cuenta, huella, names):
    if cuenta is None:
        return f"Visita {huella}"
    return names.get(cuenta) or f"Cliente sin nombre ({str(cuenta)[:4]})"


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


def _row(person, latest, names):
    """What one row says: who, how many times and the last piece of each kind.

    An alert that expired and was deleted after it was counted is not in `latest`: it is left out.
    """
    return {
        "id": person["newest"],
        "quien": _who(person["cuenta"], person["huella"], names),
        "veces": sum(kind["times"] for kind in person["kinds"]),
        "revisada": not person["waiting"],
        "cosas": [
            {
                "que": SAID.get(kind["tipo"], kind["tipo"]),
                "fragmento": latest[kind["newest"]].fragmento,
                "creada": latest[kind["newest"]].creada,
            }
            for kind in person["kinds"]
            if kind["newest"] in latest
        ],
    }


def avisos():
    """What the section shows: the two groups, attempts first."""
    alive = Alerta.vigentes()
    groups = [
        (
            "Intentos",
            "Alguien quiso saltarse las reglas.",
            alive.exclude(tipo__in=Alerta.DESCUIDOS),
        ),
        ("Cuidado de datos", "Puede ser un descuido.", alive.filter(tipo__in=Alerta.DESCUIDOS)),
    ]
    found = [(title, note, _people(alerts)) for title, note, alerts in groups]
    found = [(title, note, _room(people), len(people)) for title, note, people in found]
    rows = [person for _, _, people, _ in found for person in people]
    latest = Alerta.objects.in_bulk([k["newest"] for p in rows for k in p["kinds"]])
    names = _names({p["cuenta"] for p in rows if p["cuenta"]})
    return {
        "semana": this_week(),
        "dias": ALERT_LIFETIME.days,
        "vigilado": WATCHED,
        "grupos": [
            {
                "titulo": title,
                "nota": note,
                "mas": total - len(people),
                "avisos": [
                    row for person in people if (row := _row(person, latest, names))["cosas"]
                ],
            }
            for title, note, people, total in found
        ],
    }
