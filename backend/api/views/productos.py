"""`/api/v1/productos/`: the window of the catalogue.

Anyone reads it; only the administrator writes it (`api.permisos`), with the rules of the panel
form (`api.escritura`). The routes come from the router in `api.urls`.
"""

from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status, viewsets
from rest_framework.response import Response

from api import escritura, representacion
from api.permisos import SoloLaAdministradoraEscribe
from inventory.models import Product, Promotion
from panel.access import is_panel_admin
from ventas import catalog


def _any_product():
    """Every product, retired ones too: what the administrator reads and writes."""
    return (
        Product.objects.select_related("category", "spec", "package")
        .prefetch_related("package__items", Promotion.of_today())
        .order_by("name", "pk")
    )


def _answer(pk, **kwargs) -> Response:
    """The product as it was left, read again so it carries its price of today."""
    product = get_object_or_404(_any_product(), pk=pk)
    return Response(representacion.producto(product, admin=True), **kwargs)


def _stored(pk) -> Product:
    return get_object_or_404(Product, pk=pk)


# What a session reads depends on who it is, and a stored copy would show an old price.
@method_decorator(never_cache, name="dispatch")
class ProductoViewSet(viewsets.ViewSet):
    """The six methods of a product."""

    permission_classes = [SoloLaAdministradoraEscribe]
    lookup_value_regex = "[0-9]+"

    def _visible(self, request):
        """What this person may read: the store window, or everything for the administrator."""
        if is_panel_admin(request):
            return _any_product(), True
        return catalog.active_products(), False

    def list(self, request):
        products, admin = self._visible(request)
        return Response([representacion.producto(one, admin=admin) for one in products])

    def retrieve(self, request, pk=None):
        products, admin = self._visible(request)
        product = get_object_or_404(products, pk=pk)
        return Response(representacion.producto(product, admin=admin))

    def create(self, request):
        product = escritura.create(request, request.data)
        headers = {"Location": reverse("api:producto-detail", args=[product.pk])}
        return _answer(product.pk, status=status.HTTP_201_CREATED, headers=headers)

    def update(self, request, pk=None):
        escritura.replace(request, _stored(pk), request.data)
        return _answer(pk)

    def partial_update(self, request, pk=None):
        escritura.change(request, _stored(pk), request.data)
        return _answer(pk)

    def destroy(self, request, pk=None):
        return Response(escritura.remove(_stored(pk)))
