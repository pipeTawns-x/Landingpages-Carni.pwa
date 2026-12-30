"""What opens without an account: these addresses of the store, and no other.

The panel keeps its own list (`panel.tests`), the API its own table (`api.tests.test_permisos`) and
the blue admin asks for its own sign-in.
"""

from django.test import SimpleTestCase
from django.urls import get_resolver

from panel.tests import routes

OPEN = {
    "",
    "index.html",
    "privacidad/",
    "buscar/",
    "productos/",
    "productos/<int:pk>/",
    "productos/<int:pk>/cotizar/",
    "products.html",
    "acceso/",
    "accessweb.html",
    "hasta-pronto/",
    "carrito/",
    "carrito/resumen/",
    "carrito/total/",
    "carrito/agregar/<int:pk>/",
    "carrito/actualizar/<int:pk>/",
    "carrito/quitar/<int:pk>/",
    "carrito/pedido/",
    "pedido/confirmado/",
    "pagos/checkout/",
    "pagos/stripe/webhook/",
}


class OpenAddressesTests(SimpleTestCase):
    def test_an_address_that_opens_without_an_account_is_added_here_on_purpose(self):
        found = {
            path
            for path, _ in routes(get_resolver().url_patterns)
            if not path.startswith(("panel/", "api/v1/", "admin/"))
        }

        self.assertEqual(found, OPEN)
