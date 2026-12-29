"""`/api/v1/productos/`: the window of the catalogue.

Anyone reads it; only the administrator writes it (`api.permisos`), with the rules of the panel
form (`api.escritura`).
"""

from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.exceptions import MethodNotAllowed
from rest_framework.response import Response
from rest_framework.views import APIView

from api import escritura, representacion
from api.permisos import SoloLaAdministradoraEscribe
from inventory.models import Product, Promotion
from panel.access import is_panel_admin
from ventas import catalog


def _any_product():
    """Every product, retired ones too: what the administrator reads and writes."""
    return Product.objects.select_related("category", "spec", "package").prefetch_related(
        "package__items", Promotion.of_today()
    )


def _answer(pk, **kwargs) -> Response:
    """The product as it was left, read again so it carries its price of today."""
    product = get_object_or_404(_any_product(), pk=pk)
    return Response(representacion.producto(product, admin=True), **kwargs)


# What a session reads depends on who it is, and a stored copy would show an old price.
@method_decorator(never_cache, name="dispatch")
class ProductoAPIView(APIView):
    """The five methods, over the list (no `pk`) and over one product."""

    permission_classes = [SoloLaAdministradoraEscribe]

    def get(self, request, pk=None):
        admin = is_panel_admin(request)
        if pk is None:
            products = catalog.active_products()
            return Response([representacion.producto(one, admin=admin) for one in products])
        products = _any_product() if admin else catalog.active_products()
        product = get_object_or_404(products, pk=pk)
        return Response(representacion.producto(product, admin=admin))

    def post(self, request, pk=None):
        if pk is not None:
            raise MethodNotAllowed(request.method)
        product = escritura.create(request, request.data)
        headers = {"Location": reverse("api:producto", args=[product.pk])}
        return _answer(product.pk, status=status.HTTP_201_CREATED, headers=headers)

    def put(self, request, pk=None):
        if pk is None:
            raise MethodNotAllowed(request.method)
        product = get_object_or_404(Product, pk=pk)
        escritura.replace(request, product, request.data)
        return _answer(pk)

    def delete(self, request, pk=None):
        if pk is None:
            raise MethodNotAllowed(request.method)
        return Response(escritura.remove(get_object_or_404(Product, pk=pk)))
