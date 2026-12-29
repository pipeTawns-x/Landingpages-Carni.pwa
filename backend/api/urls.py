"""The routes of `/api/v1/`."""

from django.urls import include, path

from api.views.productos import ProductoAPIView

app_name = "api"

urlpatterns = [
    path("productos/", ProductoAPIView.as_view(), name="productos"),
    path("productos/<int:pk>/", ProductoAPIView.as_view(), name="producto"),
    path("asistente/", include("asistente.urls")),
]
