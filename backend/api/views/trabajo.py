"""`/api/v1/trabajo/pedidos/`: the orders whoever asks has to prepare, with no money in them.

Who asks comes from `cuentas.identidad.cuenta_de`; which orders are theirs, from the assignment the
panel keeps (`ventas.models.OrderAssignment`).
"""

import re

from django.utils import timezone
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from api.views.cuenta import VistaDeLaCuenta
from cuentas.identidad import cuenta_de
from cuentas.models import Trabajador
from ventas import domain
from ventas.models import OrderAssignment, PanelOrder
from ventas.ventana import DeliveryWindow
from ventas.views.comun import items_summary


class TrabajaAqui(BasePermission):
    message = "Esto es de quien trabaja en la tienda."

    def has_permission(self, request, view):
        account = cuenta_de(request)
        if account is None:
            return False
        return Trabajador.objects.filter(account_id=account, is_active=True).exists()


def _masked(phone):
    """The last two digits of a ten-digit phone, or None."""
    digits = re.sub(r"\D", "", phone or "")
    return f"********{digits[-2:]}" if len(digits) >= 10 else None


def _order(order, window):
    return {
        "id": str(order.order_id),
        "folio": str(order.order_id)[:8],
        "estado": domain.status_label(order.status, order.delivery_type),
        "entrega": timezone.localtime(window.promised_at(order.created_at)).isoformat(),
        "tipo": domain.DELIVERY_LABELS.get(order.delivery_type, order.delivery_type),
        # One text per line, so the person can tick them off.
        "articulos": [text for line in order.lines if (text := items_summary([line]))],
        "telefono": _masked(order.customer_phone),
    }


class PedidosDelTrabajo(VistaDeLaCuenta):
    permission_classes = [TrabajaAqui]

    def get(self, request):
        given = OrderAssignment.objects.filter(
            staff_ref=str(cuenta_de(request)), released_at__isnull=True
        ).values_list("order_id", flat=True)
        orders = PanelOrder.objects.filter(
            pk__in=list(given), status__in=domain.OPEN_STATUSES
        ).order_by("created_at", "order_id")
        window = DeliveryWindow.current()
        return Response({"pedidos": [_order(order, window) for order in orders]})
