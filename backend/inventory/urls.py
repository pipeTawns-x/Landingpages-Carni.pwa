"""URL routes for the inventory app."""

from django.urls import path

from inventory import views, views_packages, views_sizes

app_name = "inventory"

urlpatterns = [
    path("", views.product_list, name="list"),
    path("paquetes/nuevo/", views_packages.package_create, name="package_create"),
    path(
        "paquetes/<int:product_id>/editar/",
        views_packages.package_update,
        name="package_update",
    ),
    path("<int:product_id>/", views.product_detail, name="detail"),
    path("nuevo/", views.product_create, name="create"),
    path("<int:product_id>/editar/", views.product_update, name="update"),
    path("<int:product_id>/precio/", views.product_price, name="price"),
    path("<int:product_id>/eliminar/", views.product_delete, name="delete"),
    path("<int:product_id>/tamanos/nuevo/", views_sizes.size_add, name="size_add"),
    path("<int:product_id>/tamanos/<int:size_id>/", views_sizes.size_update, name="size_update"),
    path(
        "<int:product_id>/tamanos/<int:size_id>/quitar/",
        views_sizes.size_delete,
        name="size_delete",
    ),
]
