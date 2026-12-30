"""The routes of `ventas`: the public catalogue and the sale at the counter of the panel."""

from django.urls import path

from ventas.views import acceso, carrito, corte, grafica, landing, mostrador, productos

app_name = "ventas"

urlpatterns = [
    # The store's products.html, migrated into Django. The old address answers with a 301 so
    # links, bookmarks and the service worker of the PWA land on the new page.
    path("productos/", productos.catalogo, name="catalogo"),
    path("productos/<int:pk>/", productos.producto, name="producto"),
    path("productos/<int:pk>/cotizar/", productos.cotizar, name="producto_cotizar"),
    path("buscar/", productos.buscar, name="buscar"),
    path("products.html", productos.products_html, name="products_html"),
    path("", landing.landing, name="landing"),
    path("privacidad/", landing.privacidad, name="privacidad"),
    path("index.html", landing.index_html, name="index_html"),
    path("acceso/", acceso.acceso, name="acceso"),
    path("accessweb.html", acceso.accessweb_html, name="accessweb_html"),
    path("hasta-pronto/", acceso.despedida, name="despedida"),
    # The cart and the order of the customer: plain forms, POST/redirect/GET.
    path("carrito/", carrito.carrito, name="carrito"),
    path("carrito/resumen/", carrito.resumen, name="carrito_resumen"),
    path("carrito/agregar/<int:pk>/", carrito.agregar, name="tienda_agregar"),
    path("carrito/actualizar/<int:pk>/", carrito.actualizar, name="tienda_actualizar"),
    path("carrito/quitar/<int:pk>/", carrito.quitar, name="tienda_quitar"),
    path("carrito/pedido/", carrito.pedido, name="tienda_pedido"),
    path("pedido/confirmado/", carrito.confirmado, name="pedido_confirmado"),
    path("panel/ventas/nueva/", mostrador.nueva, name="nueva"),
    path(
        "panel/ventas/carrito/agregar/<int:pk>/", mostrador.carrito_agregar, name="carrito_agregar"
    ),
    path(
        "panel/ventas/carrito/actualizar/<int:pk>/",
        mostrador.carrito_actualizar,
        name="carrito_actualizar",
    ),
    path("panel/ventas/carrito/quitar/<int:pk>/", mostrador.carrito_quitar, name="carrito_quitar"),
    path("panel/ventas/procesar/", mostrador.procesar, name="procesar"),
    path("panel/ventas/caja/buscar/", mostrador.caja_buscar, name="caja_buscar"),
    path("panel/ventas/caja/cliente/", mostrador.caja_cliente, name="caja_cliente"),
    path("panel/ventas/caja/cuenta/", mostrador.caja_cuenta, name="caja_cuenta"),
    path("panel/ventas/caja/cotizar/", mostrador.caja_cotizar, name="caja_cotizar"),
    path("panel/ventas/caja/cobrar/", mostrador.caja_cobrar, name="caja_cobrar"),
    path("panel/ventas/pedidos/<uuid:pk>/", mostrador.pedido_detalle, name="pedido_detalle"),
    # The customer of the open ticket, one registered at the counter (clientes/urls.py).
    path("panel/ventas/cliente/<int:pk>/", mostrador.cliente_elegir, name="cliente_elegir"),
    path("panel/ventas/cliente/quitar/", mostrador.cliente_quitar, name="cliente_quitar"),
    # The cash close, only for the administration, and the page of one already made.
    path("panel/ventas/corte/", corte.corte, name="corte"),
    path("panel/ventas/corte/cerrar/", corte.corte_cerrar, name="corte_cerrar"),
    path("panel/ventas/corte/excel/", corte.corte_excel, name="corte_excel"),
    path("panel/ventas/corte/<int:number>/", corte.corte_hecho, name="corte_hecho"),
    # The sales chart, «¿Qué cortes se venden más?»: the same address answers JSON to an Ajax GET
    # and the page (the React island and its fallback table) to any other GET.
    path("panel/ventas/grafica/", grafica.VentasPorCorteView.as_view(), name="grafica"),
]
