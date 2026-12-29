"""`/api/v1/cuenta/direcciones/` and `/cuenta/facturacion/`.

Every query is narrowed to the account of whoever asks, so the address of another person, and the
ones staff wrote with no owner, answer 404.
"""

import re
import unicodedata

from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response

from address.models import Address
from api.views.cuenta import VistaDeLaCuenta
from billing_profile.models import BillingProfile
from cuentas.identidad import cuenta_de

MOST = 5
TOO_MANY = f"Ya tienes {MOST} direcciones. Borra una para guardar otra."
ON_THE_INVOICES = "Esa dirección está en tus facturas. Elige otra antes."
POSTAL_CODE = "Escribe los 5 números de tu código postal."
HOME_COUNTRY = "México"


def _is_mexico(country):
    plain = unicodedata.normalize("NFD", country).encode("ascii", "ignore").decode()
    return plain.strip().lower() == "mexico"


class Direccion(serializers.ModelSerializer):
    calle = serializers.CharField(source="street", max_length=100)
    ciudad = serializers.CharField(source="city", max_length=50)
    estado = serializers.CharField(source="state", max_length=50)
    pais = serializers.CharField(source="country", max_length=50, default=HOME_COUNTRY)
    codigo_postal = serializers.CharField(source="postal_code", max_length=10)
    en_facturas = serializers.SerializerMethodField()

    class Meta:
        model = Address
        fields = ["id", "calle", "ciudad", "estado", "pais", "codigo_postal", "en_facturas"]

    def get_en_facturas(self, row):
        return row.pk == self.context["billed"]

    def validate(self, data):
        # A PATCH brings only what changes: the rest is what the row already has.
        country = data.get("country", getattr(self.instance, "country", HOME_COUNTRY))
        code = data.get("postal_code", getattr(self.instance, "postal_code", ""))
        if _is_mexico(country) and not re.fullmatch(r"[0-9]{5}", code):
            raise serializers.ValidationError({"codigo_postal": [POSTAL_CODE]})
        return data


class Elegida(serializers.Serializer):
    direccion = serializers.IntegerField(min_value=1, max_value=2**63 - 1)


def _mine(account):
    return Address.objects.filter(account_id=account).order_by("pk")


def _billed(request):
    """The id of the address on the invoices of whoever asks, or None."""
    return (
        BillingProfile.objects.filter(user=request.user, address__account_id=cuenta_de(request))
        .values_list("address_id", flat=True)
        .first()
    )


def _lock_account(request):
    """One change of this account at a time: the others wait here until it is saved."""
    get_user_model().objects.select_for_update().get(pk=request.user.pk)


class DireccionesView(VistaDeLaCuenta):
    def get(self, request):
        rows = Direccion(_mine(cuenta_de(request)), many=True, context={"billed": _billed(request)})
        return Response({"direcciones": rows.data})

    def post(self, request):
        new = Direccion(data=request.data, context={"billed": None})
        new.is_valid(raise_exception=True)
        with transaction.atomic():
            _lock_account(request)
            if _mine(cuenta_de(request)).count() >= MOST:
                return Response({"detail": TOO_MANY}, status=status.HTTP_409_CONFLICT)
            new.save(account_id=cuenta_de(request))
        return Response(new.data, status=status.HTTP_201_CREATED)


class DireccionView(VistaDeLaCuenta):
    def _row(self, request, pk):
        return get_object_or_404(_mine(cuenta_de(request)), pk=pk)

    def get(self, request, pk):
        row = self._row(request, pk)
        return Response(Direccion(row, context={"billed": _billed(request)}).data)

    def _change(self, request, pk, *, partial):
        row = self._row(request, pk)
        changed = Direccion(
            row, data=request.data, partial=partial, context={"billed": _billed(request)}
        )
        changed.is_valid(raise_exception=True)
        changed.save()
        return Response(changed.data)

    def put(self, request, pk):
        return self._change(request, pk, partial=False)

    def patch(self, request, pk):
        return self._change(request, pk, partial=True)

    def delete(self, request, pk):
        with transaction.atomic():
            _lock_account(request)
            row = self._row(request, pk)
            if BillingProfile.objects.filter(address=row).exists():
                return Response({"detail": ON_THE_INVOICES}, status=status.HTTP_409_CONFLICT)
            row.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class FacturacionView(VistaDeLaCuenta):
    def get(self, request):
        return Response({"direccion": _billed(request)})

    def put(self, request):
        chosen = Elegida(data=request.data)
        chosen.is_valid(raise_exception=True)
        with transaction.atomic():
            _lock_account(request)
            row = get_object_or_404(
                _mine(cuenta_de(request)), pk=chosen.validated_data["direccion"]
            )
            BillingProfile.objects.update_or_create(user=request.user, defaults={"address": row})
        return Response({"direccion": row.pk})

    def delete(self, request):
        BillingProfile.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
