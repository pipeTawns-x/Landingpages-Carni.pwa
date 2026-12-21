"""The orders section of the panel, mounted at /panel/pedidos/ under the `orders` namespace.

The frame of the panel marks its menu entry with the namespace `orders` (panel/base.html), so
the board has its own URL module even though its views live in `ventas`. The printable comanda of
an order is the other page of the section: it opens from the order detail page.
"""

from django.urls import path

from ventas.views import comanda, tablero

app_name = "orders"

urlpatterns = [
    path("", tablero.tablero, name="board"),
    path("<uuid:pk>/mover/", tablero.pedido_mover, name="mover"),
    path("<uuid:pk>/comanda/", comanda.comanda, name="comanda"),
    path("reembolsar/", tablero.reembolsar, name="reembolsar"),
    path("validar-codigo/", tablero.validar_codigo, name="validar_codigo"),
]
