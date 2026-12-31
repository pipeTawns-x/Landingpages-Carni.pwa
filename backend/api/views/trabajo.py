"""`/api/v1/trabajo/`: the orders of whoever asks and works in the store, with no money in them.

`pedidos/` is the plain list of what they have; `tablero/` is their board, by stages, and
`pedidos/<id>/mover/` moves one of their orders on (`cuentas.tablero` has the rules).

Who asks comes from `cuentas.identidad.cuenta_de`; which orders are theirs, from the assignment the
panel keeps (`ventas.models.OrderAssignment`).
"""

from django.utils import timezone
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from api.views.cuenta import VistaDeLaCuenta
from cuentas import tablero, turnos
from cuentas.identidad import cuenta_de
from cuentas.models import Trabajador
from ventas import domain, throttle
from ventas.models import OrderAssignment, PanelOrder
from ventas.ventana import DeliveryWindow
from ventas.views.comun import items_summary


class TrabajaAqui(BasePermission):
    """Only who works in the store. The view finds that person in `self.trabajador`."""

    message = "Esto es de quien trabaja en la tienda."

    def has_permission(self, request, view):
        account = cuenta_de(request)
        if account is None:
            return False
        view.trabajador = Trabajador.objects.filter(account_id=account, is_active=True).first()
        return view.trabajador is not None


def _order(order, window):
    return {
        "id": str(order.order_id),
        "folio": order.folio,
        "estado": domain.status_label(order.status, order.delivery_type),
        "entrega": timezone.localtime(window.promised_at(order.created_at)).isoformat(),
        "tipo": domain.DELIVERY_LABELS.get(order.delivery_type, order.delivery_type),
        # One text per line, so the person can tick them off.
        "articulos": [text for line in order.lines if (text := items_summary([line]))],
        "telefono": tablero.masked(order.customer_phone),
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


# A quick hand moves an order every few seconds; a script, many more.
MOVES_PER_MINUTE = 60


def _board(worker):
    """Their board, after dealing out what waits. Asking for it says they are here."""
    turnos.anotar_llegada(worker)
    turnos.repartir()
    return tablero.tablero_de(worker)


class TableroView(VistaDeLaCuenta):
    permission_classes = [TrabajaAqui]

    def get(self, request):
        return Response(_board(self.trabajador))


class MoverView(VistaDeLaCuenta):
    """`{"a": <stage>, "codigo": <six digits>}`. It answers the whole board, already moved."""

    permission_classes = [TrabajaAqui]

    def post(self, request, pk):
        asked = request.data if isinstance(request.data, dict) else {}
        to, code = asked.get("a"), asked.get("codigo", "")
        if not isinstance(to, str) or not isinstance(code, str):
            return Response({"detail": "Falta decir a qué etapa pasa."}, status=400)
        if throttle.count(f"trabajo:{cuenta_de(request)}", 60) > MOVES_PER_MINUTE:
            return Response({"detail": domain.TOO_MANY_REQUESTS_MESSAGE}, status=429)
        worker = self.trabajador
        try:
            tablero.mover(worker, pk, to, code)
        except tablero.Negado as refused:
            answer = {"detail": refused.text}
            if refused.status == 409:
                # Somebody was faster: here is what is left to take.
                answer["tablero"] = _board(worker)
            return Response(answer, status=refused.status)
        return Response(_board(worker))
