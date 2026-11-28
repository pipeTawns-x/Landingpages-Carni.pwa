"""URL routes of the panel shell, mounted at /panel/."""

from django.urls import path

from panel import (
    views,
    views_compras,
    views_descuentos,
    views_inventario,
    views_secciones,
    views_stock,
)

app_name = "panel"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("acceso/", views.acceso, name="acceso"),
    path("sesion/", views.sesion, name="sesion"),
    path("salir/", views.salir, name="salir"),
    path("mas/", views.mas, name="mas"),
    path("entregas/", views.entregas, name="entregas"),
    path("inventario/", views.inventario, name="inventario"),
    path("inventario/recibir/", views_inventario.recibir, name="inv_recibir"),
    path("inventario/conteo/", views_inventario.conteo, name="inv_conteo"),
    path("inventario/traspasar/", views_inventario.traspasar, name="inv_traspasar"),
    path("inventario/despiece/", views_inventario.despiece, name="inv_despiece"),
    path(
        "inventario/disponibilidad/",
        views_inventario.disponibilidad,
        name="inv_disponibilidad",
    ),
    path("inventario/stock/", views_stock.stock_list, name="stock"),
    path("inventario/stock/ajustar/", views_stock.stock_ajustar, name="stock_ajustar"),
    path("inventario/stock/traspasar/", views_stock.stock_traspasar, name="stock_traspasar"),
    path("inventario/stock/movimientos/", views_stock.stock_movimientos, name="stock_movimientos"),
    path("clientes/", views.clientes, name="clientes"),
    path("compras/", views_compras.compras, name="compras"),
    path("descuentos/", views_descuentos.descuentos, name="descuentos"),
    path("ajustes/", views.ajustes, name="ajustes"),
    path("lealtad/", views_secciones.lealtad, name="lealtad"),
    path("lealtad/ajustes/", views_secciones.lealtad_ajustes, name="lealtad_ajustes"),
    path("lealtad/nivel/", views_secciones.lealtad_nivel, name="lealtad_nivel"),
    path(
        "lealtad/nivel/borrar/", views_secciones.lealtad_nivel_borrar, name="lealtad_nivel_borrar"
    ),
    path("lealtad/puntos/", views_secciones.lealtad_puntos, name="lealtad_puntos"),
    path("asistente/", views_secciones.asistente, name="asistente"),
    path("agenda/", views_secciones.agenda, name="agenda"),
    path("productividad/", views_secciones.productividad, name="productividad"),
    path("buildads/", views.buildads, name="buildads"),
    path("productads/", views.productads, name="productads"),
    path("invitado/<str:token>/", views.invitado, name="invitado"),
    path("invitado/<str:token>", views.invitado_sin_barra, name="invitado_sin_barra"),
]
