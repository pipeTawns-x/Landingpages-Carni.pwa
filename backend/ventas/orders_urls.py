"""The orders section of the panel, mounted at /panel/pedidos/ under the `orders` namespace.

The frame of the panel marks its menu entry with the namespace `orders` (panel/base.html), so
the board has its own URL module even though its views live in `ventas`.
"""

from django.urls import path

from ventas.views import tablero

app_name = "orders"

urlpatterns = [
    path("", tablero.tablero, name="board"),
    path("<uuid:pk>/mover/", tablero.pedido_mover, name="mover"),
    path("reembolsar/", tablero.reembolsar, name="reembolsar"),
    path("validar-codigo/", tablero.validar_codigo, name="validar_codigo"),
]
