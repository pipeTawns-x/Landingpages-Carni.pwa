"""URL routes of the panel shell, mounted at /panel/."""

from django.urls import path

from panel import (
    views,
    views_agenda,
    views_ajustes,
    views_equipo,
    views_inventario,
    views_redirects,
    views_secciones,
    views_stock,
    views_vidrio,
)

app_name = "panel"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("acceso/", views.acceso, name="acceso"),
    path("sesion/", views.sesion, name="sesion"),
    path("salir/", views.salir, name="salir"),
    path("mas/", views.mas, name="mas"),
    path("vidrio/", views_vidrio.superficie, name="superficie"),
    path("entregas/", views_redirects.entregas, name="entregas"),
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
    path("compras/", views_redirects.compras, name="compras"),
    path("descuentos/", views_redirects.descuentos, name="descuentos"),
    path("ajustes/", views_ajustes.ajustes, name="ajustes"),
    path("pedidos/<uuid:pk>/prepara/", views_equipo.asignar, name="asignar"),
    path("lealtad/", views_redirects.lealtad, name="lealtad"),
    path("lealtad/ajustes/", views_secciones.lealtad_ajustes, name="lealtad_ajustes"),
    path("lealtad/nivel/", views_secciones.lealtad_nivel, name="lealtad_nivel"),
    path(
        "lealtad/nivel/borrar/", views_secciones.lealtad_nivel_borrar, name="lealtad_nivel_borrar"
    ),
    path("lealtad/puntos/", views_secciones.lealtad_puntos, name="lealtad_puntos"),
    path("asistente/", views_secciones.asistente, name="asistente"),
    path("asistente/mensaje/", views_secciones.asistente_mensaje, name="asistente_mensaje"),
    path("agenda/", views_redirects.agenda, name="agenda"),
    path("agenda/nota/", views_agenda.crear, name="agenda_crear"),
    path("agenda/nota/<int:pk>/mover/", views_agenda.mover, name="agenda_mover"),
    path("agenda/nota/<int:pk>/hecha/", views_agenda.hecha, name="agenda_hecha"),
    path("agenda/nota/<int:pk>/borrar/", views_agenda.borrar, name="agenda_borrar"),
    path("trabajadores/", views_secciones.trabajadores, name="trabajadores"),
    path("trabajadores/equipo/", views_equipo.cambiar, name="equipo"),
    path("productividad/", views_redirects.productividad, name="productividad"),
    path("buildads/", views.buildads, name="buildads"),
    path("productads/", views.productads, name="productads"),
    path("invitado/<str:token>/", views.invitado, name="invitado"),
    path("invitado/<str:token>", views.invitado_sin_barra, name="invitado_sin_barra"),
]
