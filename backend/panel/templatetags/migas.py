"""The breadcrumb of the panel: the way back on every page, with no per-page template edit.

`{% migas as ruta %}` reads `request.resolver_match.view_name` ("namespace:name") and returns the
crumbs of that page as `[{"label": ..., "url": ... or None}]`. Every crumb but the last has a URL;
the last one is the page itself. MIGAS lists every route of the panel, of the orders, of the
inventory and of the sale at the counter, and a test fails when a route is added without an entry.
A page that has none still shows «Panel» as the current page. On the pages of one product the
«Producto» crumb says its name.

There is no list of sales in the panel: the pages of a sale go back to «Pedidos», the orders board,
which is where a sale ends up.
"""

from django import template
from django.urls import NoReverseMatch, reverse

from panel import inventario as pages

register = template.Library()

# Each crumb is (label, target). The target is a URL name, a (URL name, kwargs names) pair that is
# filled from the request's own kwargs (the product of the page), or None for the page itself.
PANEL = ("Panel", "panel:inicio")
INVENTARIO = ("Inventario", "panel:inventario")
PEDIDOS = ("Pedidos", "orders:board")
CLIENTES = ("Clientes", "panel:clientes")
PRODUCTO = ("Producto", ("inventory:detail", ("product_id",)))
EXISTENCIAS = ("Existencias", "panel:stock")
PAQUETES = ("Paquetes", "?paquetes")  # a section of Inventario, not a page


def here(label):
    return (label, None)


MIGAS = {
    "panel:inicio": [here("Panel")],
    "panel:mas": [PANEL, here("Más")],
    "panel:entregas": [PANEL, here("Pedidos")],
    "panel:inventario": [PANEL, here("Inventario")],
    "panel:inv_recibir": [PANEL, INVENTARIO, here("Recibir mercancía")],
    "panel:inv_conteo": [PANEL, INVENTARIO, here("Conteo")],
    "panel:inv_traspasar": [PANEL, INVENTARIO, here("Traspasar")],
    "panel:inv_despiece": [PANEL, INVENTARIO, here("Despiece")],
    "panel:inv_disponibilidad": [PANEL, INVENTARIO, here("Disponibilidad")],
    "panel:stock": [PANEL, INVENTARIO, here("Existencias")],
    "panel:stock_ajustar": [PANEL, INVENTARIO, EXISTENCIAS, here("Ajustar")],
    "panel:stock_traspasar": [PANEL, INVENTARIO, EXISTENCIAS, here("Traspasar")],
    "panel:stock_movimientos": [PANEL, INVENTARIO, EXISTENCIAS, here("Movimientos")],
    "panel:clientes": [PANEL, here("Clientes")],
    "panel:compras": [PANEL, here("Inventario")],
    "panel:descuentos": [PANEL, here("Inventario")],
    "panel:ajustes": [PANEL, here("Ajustes")],
    "panel:equipo": [PANEL, here("Trabajadores")],
    "panel:asignar": [PANEL, PEDIDOS, here("Quién prepara")],
    "panel:lealtad": [PANEL, here("Clientes")],
    "panel:lealtad_ajustes": [PANEL, CLIENTES, here("Ajustes")],
    "panel:lealtad_nivel": [PANEL, CLIENTES, here("Nivel")],
    "panel:lealtad_nivel_borrar": [PANEL, CLIENTES, here("Borrar nivel")],
    "panel:lealtad_puntos": [PANEL, CLIENTES, here("Puntos")],
    "panel:asistente": [PANEL, here("Asistente")],
    "panel:asistente_mensaje": [PANEL, here("Asistente")],
    "panel:agenda": [PANEL, here("Asistente")],
    "panel:agenda_crear": [PANEL, here("Asistente")],
    "panel:agenda_mover": [PANEL, here("Asistente")],
    "panel:agenda_hecha": [PANEL, here("Asistente")],
    "panel:agenda_borrar": [PANEL, here("Asistente")],
    "panel:trabajadores": [PANEL, here("Trabajadores")],
    "panel:productividad": [PANEL, here("Trabajadores")],
    "panel:buildads": [PANEL, here("BuildAds")],
    "panel:productads": [PANEL, here("ProductAds")],
    "panel:superficie": [PANEL, here("Superficie")],
    "orders:board": [PANEL, here("Pedidos")],
    "orders:mover": [PANEL, PEDIDOS, here("Mover pedido")],
    "orders:comanda": [PANEL, PEDIDOS, here("Comanda")],
    "orders:reembolsar": [PANEL, PEDIDOS, here("Reembolsar")],
    "orders:validar_codigo": [PANEL, PEDIDOS, here("Validar código")],
    "ventas:nueva": [PANEL, PEDIDOS, here("Nueva venta")],
    "ventas:carrito_agregar": [PANEL, PEDIDOS, here("Nueva venta")],
    "ventas:carrito_actualizar": [PANEL, PEDIDOS, here("Nueva venta")],
    "ventas:carrito_quitar": [PANEL, PEDIDOS, here("Nueva venta")],
    "ventas:procesar": [PANEL, PEDIDOS, here("Nueva venta")],
    "ventas:caja_buscar": [PANEL, PEDIDOS, here("Nueva venta")],
    "ventas:caja_cliente": [PANEL, PEDIDOS, here("Nueva venta")],
    "ventas:caja_cotizar": [PANEL, PEDIDOS, here("Nueva venta")],
    "ventas:caja_cobrar": [PANEL, PEDIDOS, here("Nueva venta")],
    "ventas:pedido_detalle": [PANEL, PEDIDOS, here("Pedido")],
    "inventory:list": [PANEL, INVENTARIO, here("Productos")],
    "inventory:detail": [PANEL, INVENTARIO, here("Producto")],
    "inventory:create": [PANEL, INVENTARIO, here("Nuevo producto")],
    "inventory:update": [PANEL, INVENTARIO, PRODUCTO, here("Editar")],
    "inventory:delete": [PANEL, INVENTARIO, PRODUCTO, here("Confirmar")],
    "inventory:package_create": [PANEL, PAQUETES, here("Paquete nuevo")],
    "inventory:package_update": [PANEL, PAQUETES, here("Producto")],
    "inventory:price": [PANEL, INVENTARIO, PRODUCTO, here("Precio")],
    "inventory:size_add": [PANEL, INVENTARIO, PRODUCTO, here("Nuevo tamaño")],
    "inventory:size_update": [PANEL, INVENTARIO, PRODUCTO, here("Editar tamaño")],
    "inventory:size_delete": [PANEL, INVENTARIO, PRODUCTO, here("Quitar tamaño")],
}


def resolve(target, kwargs):
    """Return the URL a crumb points to, or None when the page itself is meant."""
    if target is None:
        return None
    if target == "?paquetes":
        return pages.address("paquetes")
    if isinstance(target, tuple):
        name, keys = target
        try:
            return reverse(name, kwargs={key: kwargs[key] for key in keys})
        except (KeyError, NoReverseMatch):
            return reverse("panel:inventario")
    return reverse(target)


@register.simple_tag(takes_context=True)
def migas(context):
    """Return the crumbs of the page: `[{"label", "url"}]`, the last one with no URL."""
    request = context.get("request")
    match = getattr(request, "resolver_match", None)
    if match is None:
        return []
    crumbs = MIGAS.get(match.view_name) or [here("Panel")]
    kwargs = getattr(match, "kwargs", None) or {}
    product = getattr(context.get("product"), "name", "") or "Producto"
    result = [
        {"label": product if label == "Producto" else label, "url": resolve(target, kwargs)}
        for label, target in crumbs
    ]
    result[-1]["url"] = None
    return result
