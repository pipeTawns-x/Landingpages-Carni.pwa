"""`/api/v1/cuenta/`: the account of whoever asks, and only that one.

Every view takes the account from `cuentas.identidad.cuenta_de(request)`, never from the address
or the body, so what belongs to another person answers 404 as if it did not exist.
"""

from django.contrib.auth import logout
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import NotAuthenticated, NotFound
from rest_framework.pagination import CursorPagination
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from address.models import Address
from api.autenticacion import LlaveSupabase
from api.renglones import renglones
from billing_profile.models import BillingProfile
from cuentas.compras import compras_de
from cuentas.foto import direccion_de
from cuentas.identidad import cuenta_de
from cuentas.models import Trabajador
from cuentas.nivel import gastado_en_la_semana, nivel_de, niveles
from cuentas.sesion import abrir_sesion, cerrar_las_demas
from panel.models import Profile
from ventas.domain import OPEN_STATUSES, SALE_STATUSES, status_label
from ventas.models import AccountPhone, LoyaltyCustomer
from ventas.views.comun import items_summary


class ConCuenta(BasePermission):
    message = "Entra a tu cuenta para ver esto."

    def has_permission(self, request, view):
        return cuenta_de(request) is not None


class VistaDeLaCuenta(APIView):
    """A view of one's own things: a key or the session of the browser, and nothing is cached."""

    authentication_classes = [LlaveSupabase, SessionAuthentication]
    permission_classes = [ConCuenta]

    def permission_denied(self, request, message=None, code=None):
        """Who has no session reads our words; DRF answers them in its own, made for programs."""
        if not request.successful_authenticator:
            raise NotAuthenticated(ConCuenta.message)
        super().permission_denied(request, message=message, code=code)

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "private, no-store"
        return response


def _zone(request, account):
    """The city of the address they use, the one on the invoices first. Never the street."""
    billed = BillingProfile.objects.filter(user=request.user).values("address_id")
    mine = Address.objects.filter(account_id=account).order_by("pk").values_list("city", flat=True)
    return mine.filter(pk__in=billed).first() or mine.first()


class CuentaView(VistaDeLaCuenta):
    def get(self, request):
        account = cuenta_de(request)
        customer = LoyaltyCustomer.objects.filter(pk=account).first()
        phone = AccountPhone.objects.filter(pk=account).values_list("phone_masked", flat=True)
        worker = Trabajador.objects.filter(account_id=account, is_active=True).first()
        works = bool(worker) or Profile.objects.filter(pk=account, role=Profile.ADMIN).exists()
        levels = niveles()
        level, _ = nivel_de(gastado_en_la_semana(account), levels)
        return Response(
            {
                "nombre": (customer and customer.full_name) or "",
                "correo": request.user.email,
                "telefono": phone.first(),
                "puntos": customer.points if customer else 0,
                "nivel": level.name if level else None,
                # The owner names the levels, so the card is told which one it is, from the bottom.
                "lugar_del_nivel": levels.index(level) + 1 if level else None,
                "foto": direccion_de(account),
                "ubicacion": _zone(request, account),
                "papel": worker.role if worker else None,
                "trabaja_en_la_tienda": works,
            }
        )


def _progress(order):
    """The road of an order that is still on its way and how far it is, or None."""
    if order.status not in OPEN_STATUSES:
        return None
    road = [
        s for s in SALE_STATUSES if s != "out_for_delivery" or order.delivery_type == "delivery"
    ]
    if order.status not in road:
        return None
    return {
        "pasos": [status_label(step, order.delivery_type) for step in road],
        "va_en": road.index(order.status),
    }


def _purchase(order):
    return {
        "id": str(order.order_id),
        "folio": order.folio,
        "fecha": timezone.localtime(order.created_at).isoformat(),
        "canal": "mostrador" if order.channel == "mostrador" else "en línea",
        "estado": status_label(order.status, order.delivery_type),
        "cancelada": order.status == "cancelled",
        "avance": _progress(order),
        "articulos": items_summary(order.lines),
        "total": f"{order.total_mxn:.2f}",
    }


class Compras(CursorPagination):
    """Ten purchases to a tray, `cuantos` for another size, `despues` for where to go on."""

    page_size = 10
    page_size_query_param = "cuantos"
    max_page_size = 48
    cursor_query_param = "despues"
    ordering = ("-created_at", "-order_id")
    invalid_cursor_message = "Ese punto de tus compras ya no sirve. Vuelve a abrirlas."

    def paginate_queryset(self, queryset, request, view=None):
        self.total = queryset.count()
        try:
            return super().paginate_queryset(queryset, request, view)
        except (ValidationError, OverflowError):
            # The place it points to is not a moment: nobody got that address from here.
            raise NotFound(self.invalid_cursor_message) from None

    def get_paginated_response(self, data):
        return Response(
            {
                "total": self.total,
                "siguiente": self.get_next_link(),
                "anterior": self.get_previous_link(),
                "compras": data,
            }
        )


class ComprasView(VistaDeLaCuenta):
    def get(self, request):
        pages = Compras()
        page = pages.paginate_queryset(compras_de(cuenta_de(request)), request, view=self)
        return pages.get_paginated_response([_purchase(order) for order in page])


class CompraView(VistaDeLaCuenta):
    def get(self, request, pk):
        order = get_object_or_404(compras_de(cuenta_de(request)), pk=pk)
        return Response(_purchase(order) | {"renglones": renglones(order)})


@method_decorator(csrf_protect, name="dispatch")
class SesionView(APIView):
    """The browser trades its key for the Django session (POST) and closes it (DELETE).

    It is not the handoff to the panel: the session opened here carries no panel mark, and one
    that already has it for the same account keeps it. After a new password the page also asks to
    close the sessions of the other devices, and the keys given before this one stop working too
    (`cerrar_las_demas`).
    """

    authentication_classes = [LlaveSupabase]
    permission_classes = [AllowAny]

    def post(self, request):
        if request.auth is None:
            raise NotAuthenticated()
        asked = request.data if request.content_type == "application/json" else None
        if isinstance(asked, dict) and asked.get("cerrar_las_demas") is True:
            cerrar_las_demas(request._request, request.user, request.auth)
        abrir_sesion(request._request, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def delete(self, request):
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)
