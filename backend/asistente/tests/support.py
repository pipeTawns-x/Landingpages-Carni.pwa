"""What the tests of the assistant share: a model that keeps what it received, and accounts."""

import http.server
import json
import threading
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings

from asistente.models import Lectura, ProductoLeido
from inventory.models import Category, Product

SENTENCE = "Sella la carne a fuego alto y déjala reposar con romero."


class _ModelHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        # Written again with the accents as letters: an escaped "ñ" would hide a leak.
        sent = json.loads(self.rfile.read(length))
        self.server.received.append(json.dumps(sent, ensure_ascii=False))
        self.server.paths.append(self.path)
        message = {"role": "assistant", "content": self.server.answer}
        message["thinking"] = "RAZONAMIENTO-INTERNO"
        body = json.dumps({"message": message})
        self.send_response(self.server.status)
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *args):
        pass


class ModelStub:
    """Ollama on this machine, as far as the assistant can tell."""

    def __init__(self, test):
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _ModelHandler)
        self.server.received, self.server.paths = [], []
        self.server.answer, self.server.status = SENTENCE, 200
        self.server.handle_error = lambda *args: None
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        test.addCleanup(self.server.server_close)
        test.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    @property
    def received(self):
        """Every request body that left Django, as readable text."""
        return self.server.received

    def messages(self):
        """The messages of the last request."""
        return json.loads(self.received[-1])["messages"]

    def answers(self, text):
        self.server.answer = text


def read_the_store(*products):
    """A good reading that holds `products`, as `leer_tienda` would leave it."""
    reading = Lectura.objects.create(estado=Lectura.Estado.BUENA)
    ProductoLeido.objects.bulk_create(
        ProductoLeido(
            lectura=reading,
            producto_id=product.pk,
            nombre=product.name,
            precio=product.price_per_kg,
            unidad=product.unit_label,
            descripcion=product.description or "",
            direccion=f"/productos/{product.pk}/",
        )
        for product in products
    )
    return reading


class AssistantTestCase(TestCase):
    """The catalogue read, a model that records, and two customers."""

    def setUp(self):
        cache.clear()
        self.model = ModelStub(self)
        model_on = override_settings(ASSISTANT_MODEL_URL=self.model.url)
        model_on.enable()
        self.addCleanup(model_on.disable)

        meat = Category.objects.create(name="Res", slug="res")
        self.ribeye = Product.objects.create(
            category=meat,
            name="Rib Eye",
            price_per_kg=Decimal("350.00"),
            description="Marmoleado, para la parrilla.",
            stock=Decimal("7.5"),
        )
        self.molida = Product.objects.create(
            category=meat,
            name="Carne molida",
            price_per_kg=Decimal("140.00"),
            description="Para hamburguesas.",
            stock=Decimal("20"),
        )
        read_the_store(self.ribeye, self.molida)
        # Fixed on purpose: a random id with 13 digits in a row reads as a card number (reglas.py).
        self.ana = User.objects.create_user(username="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
        self.beto = User.objects.create_user(username="bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
        self.address = "/api/v1/asistente/mensajes/"

    def sign_in(self, user):
        """Sign `user` in; None leaves a visitor."""
        self.client.logout()
        if user is not None:
            self.client.force_login(user)

    def ask(self, text, user=None):
        cache.clear()  # the limit per minute has its own test
        self.sign_in(user)
        return self.client.post(self.address, {"mensaje": text}, content_type="application/json")

    def said(self, text, user=None):
        response = self.ask(text, user)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()
