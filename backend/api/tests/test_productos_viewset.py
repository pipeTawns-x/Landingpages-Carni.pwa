"""The window of the catalogue as a ViewSet: its six methods, and PATCH."""

from decimal import Decimal
from unittest import mock

from django.urls import resolve

from api.tests.test_productos import LIST_URL, ApiTestCase, detail
from api.views.productos import ProductoViewSet
from inventory.models import CutSpec, Product
from panel.tests import sign_in_as_panel_admin
from ventas.models import StockMovement


class RoutesTests(ApiTestCase):
    def test_the_router_hands_each_method_to_the_viewset(self):
        cases = [
            (LIST_URL, {"get": "list", "post": "create"}),
            (
                detail(1),
                {
                    "get": "retrieve",
                    "put": "update",
                    "patch": "partial_update",
                    "delete": "destroy",
                },
            ),
        ]
        for url, actions in cases:
            with self.subTest(url=url):
                view = resolve(url).func

                self.assertIs(view.cls, ProductoViewSet)
                # DRF adds `head` next to `get` on its own.
                mapped = {method: name for method, name in view.actions.items() if method != "head"}
                self.assertEqual(mapped, actions)


class PartialUpdateTests(ApiTestCase):
    def setUp(self):
        self.admin_id = sign_in_as_panel_admin(self.client)

    def patch(self, product, data):
        return self.client.patch(detail(product), data, content_type="application/json")

    def everything(self, product):
        return Product.objects.filter(pk=product.pk).values().get()

    def test_only_what_is_sent_changes(self):
        bistec = self.store["bistec"]
        Product.objects.filter(pk=bistec.pk).update(
            description="Corte delgado.",
            image_url="/img/products/bistec.webp",
            stock=Decimal("8"),
            min_quantity_kg=Decimal("0.250"),
        )
        before = self.everything(bistec)

        response = self.patch(bistec, {"nombre": "Bistec de res"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["nombre"], "Bistec de res")
        self.assertEqual(self.everything(bistec), before | {"name": "Bistec de res"})
        self.assertFalse(StockMovement.objects.exists())

    def test_it_takes_a_product_out_of_the_store_and_back(self):
        molida = self.store["molida"]

        self.patch(molida, {"activo": False})
        retired = self.everything(molida)["is_active"]
        self.patch(molida, {"activo": True})

        self.assertEqual((retired, self.everything(molida)["is_active"]), (False, True))

    def test_a_new_stock_is_written_in_the_ledger(self):
        molida = self.store["molida"]

        self.patch(molida, {"existencia": "4"})

        self.assertEqual(self.everything(molida)["stock"], Decimal("4"))
        self.assertEqual(StockMovement.objects.get(product=molida).delta, Decimal("4"))

    def test_the_stock_read_alone_moves_nothing(self):
        molida = self.store["molida"]
        Product.objects.filter(pk=molida.pk).update(stock=Decimal("8"))

        self.patch(molida, {"existencia_vista": "10", "nombre": "Molida especial"})

        self.assertEqual(self.everything(molida)["stock"], Decimal("8"))
        self.assertFalse(StockMovement.objects.exists())

    def test_it_follows_the_rules_of_the_panel_form(self):
        bistec = self.store["bistec"]
        before = self.everything(bistec)

        for data, field in (
            ({"precio_lista": "-1"}, "precio_lista"),
            ({"precio_lista": 10**30}, "precio_lista"),
            ({"nombre": ""}, "nombre"),
            ({"costo": "1"}, "costo"),
        ):
            with self.subTest(data=data):
                response = self.patch(bistec, data)

                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.json())
        self.assertEqual(self.everything(bistec), before)

    def test_only_the_administrator_and_only_a_product_that_exists(self):
        missing = self.patch(999999, {"nombre": "x"}).status_code
        self.client.logout()
        refused = self.patch(self.store["bistec"], {"nombre": "x"}).status_code

        self.assertEqual((missing, refused), (404, 403))


class ListTests(ApiTestCase):
    def test_she_also_lists_the_retired_products_and_a_visitor_does_not(self):
        Product.objects.filter(pk=self.store["molida"].pk).update(is_active=False)

        visitor = [one["nombre"] for one in self.client.get(LIST_URL).json()["productos"]]
        sign_in_as_panel_admin(self.client)
        hers = {
            one["nombre"]: one["activo"] for one in self.client.get(LIST_URL).json()["productos"]
        }

        self.assertEqual(visitor, ["Bistec", "Camiseta"])
        self.assertEqual(hers, {"Bistec": True, "Camiseta": True, "Molida": False})


class SaveTests(ApiTestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)

    def test_a_kilo_product_becomes_a_piece_in_one_request(self):
        bistec = self.store["bistec"]
        CutSpec.objects.filter(product=bistec).update(avg_piece_weight_kg=None)

        response = self.put(bistec, self.body(nombre="Bistec", unidad="pieza", cantidad_minima="0"))

        self.assertEqual(response.status_code, 200, response.content)
        bistec.refresh_from_db()
        self.assertEqual((bistec.price_unit, bistec.sale_modes), ("piece", ["pieces"]))

    def test_a_save_that_says_nothing_is_explained(self):
        with mock.patch("api.escritura.services.save_with_landing", return_value=None):
            response = self.post(self.body())

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {"non_field_errors": ["No se pudo guardar el producto. Vuelve a intentarlo."]},
        )
