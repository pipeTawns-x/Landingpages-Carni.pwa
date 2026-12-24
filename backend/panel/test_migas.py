"""The breadcrumb of the panel: the way back on every page, drawn by `panel/base.html`.

Eduardo, 2026-12-10: «Panel › Pedidos», «Panel › Entregas», «Panel › Ventas › Nueva venta». The
crumbs come from the `migas` template tag, which maps `request.resolver_match` (namespace:name)
to a list, so no page template has to carry one. «Panel» links to `panel:inicio`, every crumb but
the last is a link and the last one is `aria-current="page"`. There is no list of sales: the
«Ventas» crumb links to the orders board, where Eduardo wants to get back to.
"""

import re
from types import SimpleNamespace

from django.test import RequestFactory
from django.urls import get_resolver
from django.urls.resolvers import URLResolver

from panel.templatetags.migas import MIGAS, migas
from ventas.tests.support import SalesTestCase

# Routes that do not render the frame (the access bridge and the invite pages).
WITHOUT_FRAME = {
    "panel:acceso",
    "panel:sesion",
    "panel:salir",
    "panel:invitado",
    "panel:invitado_sin_barra",
}


PANEL_VENTAS = {
    "ventas:nueva",
    "ventas:procesar",
    "ventas:pedido_detalle",
    "ventas:carrito_agregar",
    "ventas:carrito_actualizar",
    "ventas:carrito_quitar",
    "ventas:caja_buscar",
    "ventas:caja_cliente",
    "ventas:caja_cotizar",
    "ventas:caja_cobrar",
}


def nav_of(html):
    found = re.search(r'<nav aria-label="Ruta"[^>]*>(.*?)</nav>', html, re.S)
    assert found, "no breadcrumb"
    return found.group(1)


def crumbs_of(html):
    """Return [(label, href or None, aria-current or None)] of the breadcrumb."""
    items = re.findall(r"<li[^>]*>(.*?)</li>", nav_of(html), re.S)
    crumbs = []
    for item in items:
        link = re.search(r'<a href="([^"]+)"[^>]*>(.*?)</a>', item, re.S)
        if link:
            crumbs.append((re.sub(r"<[^>]+>|\s+", " ", link.group(2)).strip(), link.group(1), None))
        else:
            label = re.sub(r"<[^>]+>|\s+", " ", item).strip()
            current = re.search(r'aria-current="([^"]+)"', item)
            crumbs.append((label, None, current.group(1) if current else None))
    return crumbs


def all_names():
    names = set()

    def walk(patterns, namespace):
        for pattern in patterns:
            if isinstance(pattern, URLResolver):
                walk(pattern.url_patterns, pattern.namespace or namespace)
            elif pattern.name:
                names.add(f"{namespace}:{pattern.name}" if namespace else pattern.name)

    walk(get_resolver().url_patterns, "")
    return names


class BreadcrumbTests(SalesTestCase):
    def test_stock_pages_are_mapped_under_inventario(self):
        request = RequestFactory().get("/panel/inventario/stock/")
        request.resolver_match = SimpleNamespace(
            view_name="panel:stock_ajustar", namespace="panel", kwargs={}
        )

        crumbs = migas({"request": request})

        self.assertEqual(
            [crumb["label"] for crumb in crumbs], ["Panel", "Inventario", "Existencias", "Ajustar"]
        )


class EveryRouteIsCoveredTests(SalesTestCase):
    def test_every_route_of_the_panel_the_orders_the_inventory_and_the_sale_has_crumbs(self):
        names = {
            name
            for name in all_names()
            if name.startswith(("panel:", "orders:", "inventory:")) or name in PANEL_VENTAS
        }
        names -= WITHOUT_FRAME

        self.assertGreater(len(names), 40)
        self.assertEqual(sorted(name for name in names if name not in MIGAS), [])

    def test_a_route_without_an_entry_still_shows_panel_as_the_current_page(self):
        request = RequestFactory().get("/panel/zzz/")
        request.resolver_match = SimpleNamespace(
            view_name="panel:no_existe", namespace="panel", kwargs={}
        )

        self.assertEqual(migas({"request": request}), [{"label": "Panel", "url": None}])

    def test_without_a_request_there_is_no_breadcrumb(self):
        self.assertEqual(migas({}), [])
