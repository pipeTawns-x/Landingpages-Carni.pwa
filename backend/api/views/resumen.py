"""`GET /api/v1/cuenta/resumen/`: this week and its level, the favourites and month by month.

Everything comes from the purchases of whoever asks (`cuentas.compras.compras_de`).
"""

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework.response import Response

from api.renglones import cantidad, en_venta, enlace, medida
from api.views.cuenta import VistaDeLaCuenta
from cuentas.compras import compras_de
from cuentas.identidad import cuenta_de
from cuentas.nivel import ZERO, devueltas, gastado_en_la_semana, nivel_de, niveles, semana
from ventas.domain import SALE_STATUSES

FAVOURITES = 5
MONTHS = 6


def _favourites(purchases):
    found = {}
    for number, order in enumerate(purchases):
        for line in order.lines or []:
            name = (line.get("product_name") or "").strip()
            if not name:
                continue
            amount, unit = medida(line)
            key = (line.get("product_id") or name, unit)
            row = found.setdefault(
                key,
                {"id": line.get("product_id"), "name": name, "unit": unit, "orders": set()}
                | {"amount": Decimal("0")},
            )
            row["orders"].add(number)
            row["amount"] += amount
    top = sorted(found.values(), key=lambda r: (-len(r["orders"]), -r["amount"], r["name"]))
    top = top[:FAVOURITES]
    sold = en_venta([row["id"] for row in top if row["id"]])
    return [
        enlace(row["id"], sold)
        | {"nombre": row["name"], "veces": len(row["orders"])}
        | cantidad(row["amount"], row["unit"])
        for row in top
    ]


def _months(purchases):
    today = timezone.localdate()
    first = today.year * 12 + today.month - MONTHS
    totals = {}
    for order in purchases:
        day = timezone.localtime(order.created_at)
        if day.year * 12 + day.month - 1 < first:
            continue
        month = totals.setdefault(f"{day:%Y-%m}", [0, ZERO])
        month[0] += 1
        month[1] += order.total_mxn
    return [
        {"mes": month, "compras": count, "total": f"{total:.2f}"}
        for month, (count, total) in sorted(totals.items(), reverse=True)
    ]


class ResumenView(VistaDeLaCuenta):
    def get(self, request):
        account = cuenta_de(request)
        spend = gastado_en_la_semana(account)
        level, ahead = nivel_de(spend, niveles())
        following = None
        if level is not None and ahead is not None:
            following = {
                "nombre": ahead.name,
                "desde": f"{ahead.min_spend_mxn:.2f}",
                "falta": f"{ahead.min_spend_mxn - spend:.2f}",
            }
        # Paid, neither cancelled nor given back.
        purchases = list(
            compras_de(account)
            .filter(status__in=SALE_STATUSES)
            .exclude(pk__in=devueltas())
            .only("order_id", "created_at", "total_mxn", "lines")
        )
        return Response(
            {
                "semana": {
                    "gastado": f"{spend:.2f}",
                    "nivel": level.name if level else None,
                    "siguiente": following,
                    "termina": (semana()[1] - timedelta(days=1)).date().isoformat(),
                },
                "favoritos": _favourites(purchases),
                "meses": _months(purchases),
            }
        )
