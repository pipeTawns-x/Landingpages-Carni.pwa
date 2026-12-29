"""`/api/v1/productos/`: anyone reads what the store shows, only the administrator writes.

The addresses are written out on purpose: they are the contract Postman and the pages use.
"""

from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client, TestCase
from django.utils import timezone

from inventory.models import CutSpec, Product, Promotion
from inventory.tests import insert_order_item
from panel.tests import sign_in_as_panel_admin
from ventas.models import StockMovement
from ventas.tests.support import make_store

LIST_URL = "/api/v1/productos/"

PUBLIC_FIELDS = {
    "id",
    "nombre",
    "descripcion",
    "categoria",
    "imagen",
    "url",
    "unidad",
    "precio",
    "precio_antes",
    "precio_libra",
    "disponibilidad",
    "disponible_desde",
    "formas_de_venta",
    "para_personas",
}
ADMIN_FIELDS = PUBLIC_FIELDS | {"precio_lista", "cantidad_minima", "existencia", "activo"}


def detail(product_or_pk):
    pk = getattr(product_or_pk, "pk", product_or_pk)
    return f"{LIST_URL}{pk}/"


class ApiTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.store = make_store()

    def body(self, **changes):
        """A whole product, the way PUT wants it."""
        return {
            "nombre": "Arrachera",
            "categoria": self.store["meat"].pk,
            "descripcion": "Marinada en casa.",
            "precio_lista": "189.50",
            "unidad": "kg",
            "cantidad_minima": "0.5",
            "existencia": "5",
            "activo": True,
        } | changes

    def post(self, data, client=None):
        return (client or self.client).post(LIST_URL, data, content_type="application/json")

    def put(self, product, data, client=None):
        return (client or self.client).put(detail(product), data, content_type="application/json")

    def names(self):
        return set(Product.objects.values_list("name", flat=True))


class ReadTests(ApiTestCase):
    """What a visitor without an account gets: the store window and nothing else."""

    def test_the_list_is_what_the_store_sells_now(self):
        self.store["molida"].is_active = False
        self.store["molida"].save()

        response = self.client.get(LIST_URL)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [one["nombre"] for one in response.json()["productos"]], ["Bistec", "Camiseta"]
        )

    def test_a_product_says_what_the_store_says_and_no_more(self):
        bistec = self.store["bistec"]
        bistec.stock = Decimal("37.5")
        bistec.description = "Corte delgado."
        bistec.save()

        response = self.client.get(detail(bistec))

        data = response.json()
        self.assertEqual(set(data), PUBLIC_FIELDS)
        self.assertEqual(data["nombre"], "Bistec")
        self.assertEqual(data["descripcion"], "Corte delgado.")
        self.assertEqual(
            data["categoria"], {"id": self.store["meat"].pk, "slug": "res", "nombre": "Res"}
        )
        self.assertEqual(data["url"], f"/productos/{bistec.pk}/")
        self.assertEqual(data["unidad"], "kg")
        self.assertEqual(data["precio"], "200.00")
        self.assertIsNone(data["precio_antes"])
        self.assertEqual(data["precio_libra"], "90.72")
        self.assertEqual(data["formas_de_venta"], ["dinero", "peso", "piezas"])
        self.assertEqual(data["disponibilidad"], "disponible")
        self.assertNotIn("37.5", response.content.decode())

    def test_a_piece_has_no_price_per_pound(self):
        data = self.client.get(detail(self.store["camiseta"])).json()

        self.assertEqual(data["unidad"], "pieza")
        self.assertEqual(data["precio"], "250.00")
        self.assertIsNone(data["precio_libra"])
        self.assertEqual(data["formas_de_venta"], ["piezas"])

    def test_a_running_discount_shows_the_price_of_today_and_the_one_before(self):
        now = timezone.now()
        Promotion.objects.create(
            product=self.store["bistec"],
            kind=Promotion.Kind.PERCENT,
            value=Decimal("10"),
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(hours=1),
        )

        data = self.client.get(detail(self.store["bistec"])).json()

        self.assertEqual(data["precio"], "180.00")
        self.assertEqual(data["precio_antes"], "200.00")

    def test_availability_is_a_word_and_never_a_number(self):
        molida = self.store["molida"]
        molida.stock = Decimal("0")
        molida.save()
        self.assertEqual(self.client.get(detail(molida)).json()["disponibilidad"], "segundo_lote")

        Product.objects.filter(pk=molida.pk).update(availability="out_until_notice")
        self.assertEqual(self.client.get(detail(molida)).json()["disponibilidad"], "sin_stock")

    def test_what_the_store_does_not_show_is_a_404(self):
        self.store["molida"].is_active = False
        self.store["molida"].save()

        for url in (detail(self.store["molida"]), detail(999999), f"{LIST_URL}abc/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_the_answer_is_not_kept_by_anybody(self):
        response = self.client.get(detail(self.store["bistec"]))

        self.assertIn("no-store", response["Cache-Control"])


class AdminReadTests(ApiTestCase):
    """The administrator also reads what she needs to send a product back."""

    def setUp(self):
        self.admin_id = sign_in_as_panel_admin(self.client)

    def test_she_sees_the_stock_the_list_price_and_a_retired_product(self):
        molida = self.store["molida"]
        molida.stock = Decimal("7.5")
        molida.is_active = False
        molida.save()

        data = self.client.get(detail(molida)).json()

        self.assertEqual(set(data), ADMIN_FIELDS)
        self.assertEqual(data["existencia"], "7.5")
        self.assertEqual(data["precio_lista"], "140.00")
        self.assertEqual(data["cantidad_minima"], "0")
        self.assertIs(data["activo"], False)


class NobodyElseWritesTests(ApiTestCase):
    def assert_nothing_happens(self):
        before = list(Product.objects.order_by("pk").values("name", "price_per_kg", "is_active"))
        bistec = self.store["bistec"]

        statuses = [
            self.post(self.body()).status_code,
            self.put(bistec, self.body()).status_code,
            self.client.delete(detail(bistec)).status_code,
        ]

        self.assertEqual(statuses, [403, 403, 403])
        after = list(Product.objects.order_by("pk").values("name", "price_per_kg", "is_active"))
        self.assertEqual(after, before)

    def test_without_an_account(self):
        self.assert_nothing_happens()

    def test_with_the_account_of_a_customer(self):
        self.client.force_login(get_user_model().objects.create_user("a-customer"))

        self.assert_nothing_happens()

    def test_after_the_role_was_taken_away(self):
        admin_id = sign_in_as_panel_admin(self.client)
        with connection.cursor() as cursor:
            cursor.execute("UPDATE profiles SET role = 'customer' WHERE id = %s", [admin_id.hex])

        self.assert_nothing_happens()

    def test_a_page_of_another_site_cannot_write_with_her_session(self):
        client = Client(enforce_csrf_checks=True)
        sign_in_as_panel_admin(client)

        refused = self.post(self.body(), client=client)
        token = "t" * 32
        client.cookies[settings.CSRF_COOKIE_NAME] = token
        accepted = client.post(
            LIST_URL, self.body(), content_type="application/json", HTTP_X_CSRFTOKEN=token
        )

        self.assertEqual(refused.status_code, 403)
        self.assertEqual(accepted.status_code, 201)
        self.assertEqual(Product.objects.filter(name="Arrachera").count(), 1)


class CreateTests(ApiTestCase):
    def setUp(self):
        self.admin_id = sign_in_as_panel_admin(self.client)

    def test_it_creates_the_product_and_writes_its_stock_in_the_ledger(self):
        response = self.post(self.body())

        self.assertEqual(response.status_code, 201)
        product = Product.objects.get(name="Arrachera")
        self.assertEqual(response["Location"], detail(product))
        self.assertEqual(response.json()["existencia"], "5")
        self.assertEqual(product.price_per_kg, Decimal("189.50"))
        self.assertEqual(product.price_per_lb, Decimal("85.96"))
        self.assertEqual(product.min_quantity_kg, Decimal("0.500"))
        movement = StockMovement.objects.get(product=product)
        self.assertEqual(movement.delta, Decimal("5"))
        self.assertEqual(movement.staff_ref, str(self.admin_id))

    def test_three_fields_are_enough(self):
        response = self.post(
            {"nombre": "Chorizo", "categoria": self.store["meat"].pk, "precio_lista": 120}
        )

        self.assertEqual(response.status_code, 201)
        product = Product.objects.get(name="Chorizo")
        self.assertTrue(product.is_active)
        self.assertEqual(product.price_unit, "kg")
        self.assertEqual(product.stock, 0)

    def test_a_piece_is_counted_in_pieces(self):
        self.post(self.body(unidad="pieza", cantidad_minima="0"))

        product = Product.objects.get(name="Arrachera")
        self.assertEqual(product.price_unit, "piece")
        self.assertEqual(product.sale_modes, ["pieces"])

    def test_it_follows_the_rules_of_the_panel_form(self):
        cases = [
            ({"precio_lista": "-5"}, "precio_lista", "El precio debe ser mayor que cero."),
            ({"precio_lista": "0"}, "precio_lista", "El precio debe ser mayor que cero."),
            ({"precio_lista": "caro"}, "precio_lista", "Escribe el precio como un número"),
            ({"nombre": ""}, "nombre", None),
            ({"categoria": 999999}, "categoria", None),
            ({"existencia": "-1"}, "existencia", None),
            ({"unidad": "libra"}, "unidad", "Usa kg, pieza o paquete."),
            ({"activo": "no"}, "activo", "Manda true o false."),
            ({"nombre": {"es": "x"}}, "nombre", None),
            ({"precio": "1"}, "precio", "Este campo no existe o no se puede escribir."),
            ({"costo": "1"}, "costo", "Este campo no existe o no se puede escribir."),
        ]
        before = self.names()
        for changes, field, message in cases:
            with self.subTest(changes=changes):
                response = self.post(self.body(**changes))

                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.json())
                if message:
                    self.assertIn(message, response.json()[field][0])
        self.assertEqual(self.names(), before)

    def test_a_number_nobody_types_is_refused_and_never_a_crash(self):
        huge = 10**30

        statuses = [
            self.post(self.body(categoria=huge)).status_code,
            self.post(self.body(precio_lista=huge)).status_code,
            self.post(self.body(nombre="a\u0000b")).status_code,
            self.client.get(detail(huge)).status_code,
            self.client.delete(detail(huge)).status_code,
        ]

        self.assertEqual(statuses, [400, 400, 400, 404, 404])
        self.assertEqual(self.names(), {"Bistec", "Molida", "Camiseta"})

    def test_the_body_has_to_be_one_product(self):
        for data in ([self.body()], "{broken"):
            with self.subTest(data=data):
                self.assertEqual(self.post(data).status_code, 400)


class ReplaceTests(ApiTestCase):
    def setUp(self):
        self.admin_id = sign_in_as_panel_admin(self.client)

    def test_each_method_goes_to_its_address(self):
        bistec = self.store["bistec"]

        statuses = [
            self.client.put(LIST_URL, self.body(), content_type="application/json").status_code,
            self.client.delete(LIST_URL).status_code,
            self.client.post(
                detail(bistec), self.body(), content_type="application/json"
            ).status_code,
        ]

        self.assertEqual(statuses, [405, 405, 405])
        self.assertEqual(self.names(), {"Bistec", "Molida", "Camiseta"})

    def test_it_replaces_the_product(self):
        bistec = self.store["bistec"]

        response = self.put(bistec, self.body(nombre="Bistec de res", precio_lista="215"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["precio_lista"], "215.00")
        bistec.refresh_from_db()
        self.assertEqual(bistec.name, "Bistec de res")
        self.assertEqual(bistec.price_per_kg, Decimal("215.00"))
        self.assertEqual(bistec.stock, Decimal("5"))

    def test_the_cut_of_the_product_stays(self):
        bistec = self.store["bistec"]

        self.put(bistec, self.body(nombre="Bistec"))

        bistec.refresh_from_db()
        self.assertEqual(bistec.sale_modes, ["money", "weight", "pieces"])
        self.assertEqual(CutSpec.objects.get(product=bistec).avg_piece_weight_kg, Decimal("0.150"))

    def test_it_wants_the_whole_product(self):
        bistec = self.store["bistec"]
        data = self.body()
        del data["activo"], data["existencia"]

        response = self.put(bistec, data)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()), {"activo", "existencia"})
        bistec.refresh_from_db()
        self.assertEqual(bistec.name, "Bistec")

    def test_the_optional_text_that_is_left_out_is_emptied(self):
        bistec = self.store["bistec"]
        bistec.description = "Vieja"
        bistec.save()
        data = self.body()
        del data["descripcion"]

        self.put(bistec, data)

        bistec.refresh_from_db()
        self.assertFalse(bistec.description)

    def test_a_negative_price_changes_nothing(self):
        bistec = self.store["bistec"]

        response = self.put(bistec, self.body(precio_lista="-1"))

        self.assertEqual(response.status_code, 400)
        bistec.refresh_from_db()
        self.assertEqual((bistec.name, bistec.price_per_kg), ("Bistec", Decimal("200.00")))

    def test_a_sale_made_after_reading_is_not_overwritten(self):
        bistec = self.store["bistec"]
        Product.objects.filter(pk=bistec.pk).update(stock=Decimal("8"))  # it was 10 when read

        self.put(bistec, self.body(existencia="12", existencia_vista="10"))

        bistec.refresh_from_db()
        self.assertEqual(bistec.stock, Decimal("10"))  # the two that came in, on top of the 8

    def test_an_unknown_product_is_a_404(self):
        self.assertEqual(self.put(999999, self.body()).status_code, 404)


class RemoveTests(ApiTestCase):
    def setUp(self):
        self.admin_id = sign_in_as_panel_admin(self.client)

    def test_a_product_nobody_bought_is_deleted(self):
        molida = self.store["molida"]

        response = self.client.delete(detail(molida))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["resultado"], "borrado")
        self.assertFalse(Product.objects.filter(pk=molida.pk).exists())

    def test_a_product_with_orders_is_only_retired(self):
        molida = self.store["molida"]
        insert_order_item(molida)

        response = self.client.delete(detail(molida))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["resultado"], "retirado")
        self.assertIn("pedidos", response.json()["detalle"])
        molida.refresh_from_db()
        self.assertFalse(molida.is_active)

    def test_a_product_with_stock_history_is_only_retired(self):
        molida = self.store["molida"]
        StockMovement.objects.create(product=molida, delta=Decimal("1"), reason="count")

        response = self.client.delete(detail(molida))

        self.assertEqual(response.json()["resultado"], "retirado")
        self.assertIn("inventario", response.json()["detalle"])

    def test_after_retiring_it_the_store_no_longer_shows_it(self):
        molida = self.store["molida"]
        insert_order_item(molida)
        self.client.delete(detail(molida))
        self.client.logout()

        self.assertEqual(self.client.get(detail(molida)).status_code, 404)

    def test_an_unknown_product_is_a_404(self):
        self.assertEqual(self.client.delete(detail(999999)).status_code, 404)
