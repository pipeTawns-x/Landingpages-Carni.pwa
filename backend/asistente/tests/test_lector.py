"""`manage.py leer_tienda` reads the real pages of the store, served by a live server.

The hostile cases (a jump to another site, a page that is too big or too slow) need a server
that behaves badly, so those, and only those, use a stub.
"""

import http.server
import threading
import time
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import LiveServerTestCase, TestCase, override_settings
from django.utils import timezone

from asistente import lector
from asistente.models import Lectura
from inventory.models import Category, Product


def make_catalogue(extra=0):
    meat = Category.objects.create(name="Res", slug="res")
    ribeye = Product.objects.create(
        category=meat,
        name="Rib Eye",
        price_per_kg=Decimal("1250.50"),
        description="Marmoleado, para la parrilla.",
        stock=Decimal("7.5"),
    )
    camiseta = Product.objects.create(
        category=meat,
        name="Camiseta",
        price_per_kg=Decimal("250.00"),
        price_unit="piece",
        stock=Decimal("0"),
    )
    Product.objects.create(
        category=meat, name="Apagado", price_per_kg=Decimal("10"), is_active=False
    )
    for number in range(extra):
        Product.objects.create(
            category=meat, name=f"Corte {number:02d}", price_per_kg=Decimal("100.00")
        )
    return ribeye, camiseta


def read():
    """Run the command and return what it printed."""
    out = StringIO()
    call_command("leer_tienda", stdout=out)
    return out.getvalue()


@mock.patch.object(lector, "PAUSE_SECONDS", 0)
class ReadTheStoreTests(LiveServerTestCase):
    def setUp(self):
        self.ribeye, self.camiseta = make_catalogue(extra=28)
        settings_on = override_settings(STORE_ORIGIN=self.live_server_url)
        settings_on.enable()
        self.addCleanup(settings_on.disable)

    def test_it_reads_every_product_following_the_next_page_link(self):
        out = read()

        reading = Lectura.ultima_buena()
        self.assertIn("30 productos", out)
        self.assertEqual(reading.productos.count(), 30)
        self.assertFalse(reading.productos.filter(nombre="Apagado").exists())
        ribeye = reading.productos.get(producto_id=self.ribeye.pk)
        self.assertEqual(ribeye.nombre, "Rib Eye")
        self.assertEqual(ribeye.precio, Decimal("1250.50"))
        self.assertEqual(ribeye.unidad, "kg")
        self.assertEqual(ribeye.existencia, "Quedan 7.5 kg")
        self.assertEqual(ribeye.descripcion, "Marmoleado, para la parrilla.")
        self.assertEqual(ribeye.direccion, f"/productos/{self.ribeye.pk}/")
        shirt = reading.productos.get(producto_id=self.camiseta.pk)
        self.assertEqual(shirt.unidad, "pieza")
        self.assertEqual(shirt.existencia, "Sin stock: sale en segundo lote")
        self.assertIsNotNone(reading.terminada)

    def test_a_reading_that_stops_half_way_keeps_the_last_good_one(self):
        read()
        good = Lectura.ultima_buena()

        with mock.patch.object(lector, "MAX_PAGES", 5), self.assertRaises(CommandError):
            read()

        self.assertEqual(Lectura.ultima_buena().pk, good.pk)
        failed = Lectura.objects.exclude(pk=good.pk).get()
        self.assertEqual(failed.estado, Lectura.Estado.FALLIDA)
        self.assertIn("5 páginas", failed.error)
        self.assertEqual(failed.productos.count(), 0)

    def test_a_page_over_the_size_limit_stops_the_reading(self):
        with mock.patch.object(lector, "MAX_BYTES", 500), self.assertRaises(CommandError):
            read()

        self.assertIsNone(Lectura.ultima_buena())

    def test_a_store_with_no_products_is_not_a_good_reading(self):
        read()
        Product.objects.update(is_active=False)

        with self.assertRaises(CommandError):
            read()

        self.assertEqual(Lectura.ultima_buena().productos.count(), 30)

    def test_the_address_never_comes_as_a_parameter(self):
        with self.assertRaises((CommandError, TypeError)):
            call_command("leer_tienda", "http://example.com/")


class Stub(http.server.BaseHTTPRequestHandler):
    """A server whose answer each test chooses; it keeps the paths it was asked for."""

    status, headers, body, delay = 200, {}, b"", 0

    def do_GET(self):
        self.server.asked.append(self.path)
        time.sleep(self.delay)
        self.send_response(self.status)
        for name, value in self.headers_out.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(self.body)

    def log_message(self, *args):
        pass


@mock.patch.object(lector, "PAUSE_SECONDS", 0)
class HostilePageTests(TestCase):
    def serve(self, status=200, headers=None, body=b"", delay=0):
        handler = type(
            "Handler",
            (Stub,),
            {"status": status, "headers_out": headers or {}, "body": body, "delay": delay},
        )
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        server.asked = []
        server.handle_error = lambda *args: None  # a client that gave up
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server, f"http://127.0.0.1:{server.server_address[1]}"

    def fail_reading(self, origin):
        with override_settings(STORE_ORIGIN=origin), self.assertRaises(CommandError):
            read()
        self.assertEqual(Lectura.objects.get().estado, Lectura.Estado.FALLIDA)

    def test_a_jump_to_another_site_is_never_followed(self):
        other, other_origin = self.serve()
        _, origin = self.serve(status=302, headers={"Location": f"{other_origin}/productos/"})

        self.fail_reading(origin)

        self.assertEqual(other.asked, [])

    def test_a_link_to_another_site_is_never_followed(self):
        other, other_origin = self.serve()
        page = (
            '<ul data-product-grid><li><a class="tw-card-shell__enlace" '
            f'href="{other_origin}/productos/1/">+</a></li></ul>'
        )
        _, origin = self.serve(body=page.encode())

        self.fail_reading(origin)

        self.assertEqual(other.asked, [])

    def test_a_slow_page_stops_the_reading(self):
        _, origin = self.serve(delay=1)

        with mock.patch.object(lector, "TIMEOUT_SECONDS", 0.2):
            self.fail_reading(origin)

    def test_only_one_reading_runs_at_a_time(self):
        server, origin = self.serve()
        Lectura.objects.create(estado=Lectura.Estado.EN_CURSO)

        with override_settings(STORE_ORIGIN=origin), self.assertRaises(CommandError):
            read()

        self.assertEqual(server.asked, [])
        self.assertEqual(Lectura.objects.count(), 1)

    def test_a_reading_left_hanging_does_not_block_forever(self):
        _, origin = self.serve()
        stale = Lectura.objects.create(
            estado=Lectura.Estado.EN_CURSO,
            iniciada=timezone.now() - lector.STALE_AFTER * 2,
        )

        with override_settings(STORE_ORIGIN=origin), self.assertRaises(CommandError):
            read()

        stale.refresh_from_db()
        self.assertEqual(stale.estado, Lectura.Estado.FALLIDA)
        self.assertEqual(Lectura.objects.count(), 2)

    def test_a_price_that_is_not_one_stops_the_reading(self):
        for said in ("NaN", "Infinity", "-5", "0", "999999999999"):
            page = lector.parse(
                '<section data-ficha><h1 class="ficha__titulo">Rib Eye</h1>'
                f'<p class="ficha__precio">${said}</p></section>'
            )
            with self.subTest(said=said), self.assertRaises(lector.ReadingFailed):
                lector._product(page, "http://tienda.example/productos/7/")
