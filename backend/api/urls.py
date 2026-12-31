"""The routes of `/api/v1/`."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from api.views.cuenta import ComprasView, CompraView, CuentaView, SesionView
from api.views.direcciones import DireccionesView, DireccionView, FacturacionView
from api.views.foto import FotoView
from api.views.productos import ProductoViewSet
from api.views.resumen import ResumenView
from api.views.trabajo import MoverView, PedidosDelTrabajo, TableroView

app_name = "api"

router = DefaultRouter()
router.register("productos", ProductoViewSet, basename="producto")

urlpatterns = [
    path("asistente/", include("asistente.urls")),
    path("cuenta/", CuentaView.as_view(), name="cuenta"),
    path("cuenta/foto/", FotoView.as_view(), name="foto"),
    path("cuenta/sesion/", SesionView.as_view(), name="sesion"),
    path("cuenta/compras/", ComprasView.as_view(), name="compras"),
    path("cuenta/compras/<uuid:pk>/", CompraView.as_view(), name="compra"),
    path("cuenta/resumen/", ResumenView.as_view(), name="resumen"),
    path("cuenta/direcciones/", DireccionesView.as_view(), name="direcciones"),
    path("cuenta/direcciones/<int:pk>/", DireccionView.as_view(), name="direccion"),
    path("cuenta/facturacion/", FacturacionView.as_view(), name="facturacion"),
    path("trabajo/pedidos/", PedidosDelTrabajo.as_view(), name="trabajo_pedidos"),
    path("trabajo/pedidos/<uuid:pk>/mover/", MoverView.as_view(), name="trabajo_mover"),
    path("trabajo/tablero/", TableroView.as_view(), name="trabajo_tablero"),
    *router.urls,
]
