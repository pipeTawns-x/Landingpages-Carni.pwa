"""URLs of the customer sign-up at the counter (/panel/clientes/..., namespace `clientes`)."""

from django.urls import path

from clientes import views

app_name = "clientes"

urlpatterns = [
    path("alta/", views.alta, name="alta"),
    path("<int:pk>/invitacion/", views.invitacion, name="invitacion"),
]
