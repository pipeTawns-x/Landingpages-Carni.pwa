"""The alerts of the chat in simple words, for the administrator of the store."""

from datetime import timedelta

from django.db import DatabaseError
from django.db.models import Count, F
from django.utils import timezone

from asistente.models import ALERT_LIFETIME, Alerta
from ventas.models import LoyaltyCustomer

WEEK = timedelta(days=7)
SHOWN = 30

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


def _who(alert, names):
    if alert.cuenta is None:
        return f"Visita {alert.huella}"
    return names.get(alert.cuenta) or f"Cliente sin nombre ({str(alert.cuenta)[:4]})"


def avisos():
    """What the section shows: the two groups, what still waits for review first."""
    alive = Alerta.vigentes()
    counted = alive.order_by().values("cuenta", "huella").annotate(times=Count("pk"))
    times = {(who["cuenta"], who["huella"]): who["times"] for who in counted}
    ordered = alive.order_by(F("revisada").asc(nulls_first=True), "-creada", "-pk")
    groups = [
        ("Cuidado de datos", "Puede ser un descuido.", ordered.filter(tipo__in=Alerta.DESCUIDOS)),
        (
            "Intentos",
            "Alguien quiso saltarse las reglas.",
            ordered.exclude(tipo__in=Alerta.DESCUIDOS),
        ),
    ]
    shown = [(title, note, list(found[:SHOWN]), found.count()) for title, note, found in groups]
    names = _names({a.cuenta for _, _, alerts, _ in shown for a in alerts if a.cuenta})
    return {
        "semana": this_week(),
        "dias": ALERT_LIFETIME.days,
        "vigilado": WATCHED,
        "grupos": [
            {
                "titulo": title,
                "nota": note,
                "mas": total - len(alerts),
                "avisos": [
                    {
                        "id": a.pk,
                        "quien": _who(a, names),
                        "veces": times[(a.cuenta, a.huella)],
                        "que": SAID.get(a.tipo, a.get_tipo_display()),
                        "fragmento": a.fragmento,
                        "creada": a.creada,
                        "revisada": a.revisada,
                    }
                    for a in alerts
                ],
            }
            for title, note, alerts, total in shown
        ],
    }
