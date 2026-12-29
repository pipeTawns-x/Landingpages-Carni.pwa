"""The routes of `/api/v1/`."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from api.views.cuenta import ComprasView, CompraView, CuentaView, SesionView
from api.views.productos import ProductoViewSet
from api.views.trabajo import PedidosDelTrabajo

app_name = "api"

router = DefaultRouter()
router.register("productos", ProductoViewSet, basename="producto")

urlpatterns = [
    path("asistente/", include("asistente.urls")),
    path("cuenta/", CuentaView.as_view(), name="cuenta"),
    path("cuenta/sesion/", SesionView.as_view(), name="sesion"),
    path("cuenta/compras/", ComprasView.as_view(), name="compras"),
    path("cuenta/compras/<uuid:pk>/", CompraView.as_view(), name="compra"),
    path("trabajo/pedidos/", PedidosDelTrabajo.as_view(), name="trabajo_pedidos"),
    *router.urls,
]
