"""The routes of `/api/v1/`. Only the assistant is mounted, and it has no route yet."""

from django.urls import include, path

app_name = "api"

urlpatterns = [
    path("asistente/", include("asistente.urls")),
]
