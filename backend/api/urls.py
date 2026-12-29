"""The routes of `/api/v1/`."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from api.views.productos import ProductoViewSet

app_name = "api"

router = DefaultRouter()
router.register("productos", ProductoViewSet, basename="producto")

urlpatterns = [
    path("asistente/", include("asistente.urls")),
    *router.urls,
]
