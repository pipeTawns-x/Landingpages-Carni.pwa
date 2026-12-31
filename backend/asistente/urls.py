"""The routes of the store assistant, under `/api/v1/asistente/`."""

from django.urls import path

from asistente import views

app_name = "asistente"

urlpatterns = [
    path("mensajes/", views.mensajes, name="mensajes"),
    path("alertas/<int:pk>/revisada/", views.revisar_alerta, name="alerta_revisada"),
    path("alertas/<int:pk>/negar/", views.negar_acceso, name="acceso_negar"),
    path("accesos/devolver/", views.devolver_acceso, name="acceso_devolver"),
]
