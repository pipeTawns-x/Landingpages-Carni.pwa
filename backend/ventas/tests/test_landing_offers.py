"""The offers of the landing come from the view (`ofertas` in the context) and the contact e-mail
from `NEGOCIO` (#3439: one e-mail, contacto@carniceriasenmisericordia.com)."""

from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.shortcuts import render
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from inventory.models import Category, Product, Promotion
from ventas import catalog
from ventas.models import StoreSettings
from ventas.negocio import NEGOCIO


class EmailTests(SimpleTestCase):
    def test_the_business_has_its_one_contact_email(self):
        self.assertEqual(NEGOCIO["correo"], "contacto@carniceriasenmisericordia.com")


class LandingOffersTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        meat = Category.objects.create(name="Res", slug="res")
        cls.packages = Category.objects.create(name="Ofertas", slug="ofertas")
        cls.ribeye = Product.objects.create(
            category=meat, name="Ribeye", price_per_kg=Decimal("500.00")
        )
        cls.paquete = Product.objects.create(
            category=cls.packages, name="Paquete parrillero", price_per_kg=Decimal("899.00")
        )

    def promote(self, product, *, starts, ends, active=True):
        now = timezone.now()
        return Promotion.objects.create(
            product=product,
            kind="percent",
            value=Decimal("10"),
            starts_at=now + starts,
            ends_at=now + ends,
            is_active=active,
        )

    def offers(self):
        """What the VIEW hands to the template (a tag inside the template does not count)."""
        with mock.patch("ventas.views.landing.render", wraps=render) as drawn:
            self.client.get(reverse("ventas:landing"))
        return drawn.call_args.args[2]["ofertas"]

    def test_a_running_promotion_is_an_offer_with_its_discounted_price(self):
        self.promote(self.ribeye, starts=timedelta(hours=-1), ends=timedelta(hours=1))

        offers = self.offers()

        self.assertEqual([offer["producto"] for offer in offers], [self.ribeye])
        self.assertEqual(offers[0]["precio"], Decimal("450.00"))
        self.assertEqual(offers[0]["antes"], Decimal("500.00"))

    def test_without_a_running_promotion_it_shows_the_offers_category(self):
        self.promote(self.ribeye, starts=timedelta(hours=1), ends=timedelta(hours=2))
        self.promote(self.ribeye, starts=timedelta(hours=-2), ends=timedelta(hours=-1))
        self.promote(self.ribeye, starts=timedelta(hours=-1), ends=timedelta(hours=1), active=False)

        offers = self.offers()

        self.assertEqual([offer["producto"] for offer in offers], [self.paquete])
        self.assertIsNone(offers[0]["antes"])

    def test_the_view_and_the_template_tag_give_the_same_offers(self):
        from ventas.templatetags.escaparate import ofertas_vigentes

        self.promote(self.ribeye, starts=timedelta(hours=-1), ends=timedelta(hours=1))

        self.assertEqual(ofertas_vigentes(), catalog.running_offers())
        self.assertEqual(self.offers(), catalog.running_offers())


class MinimumOrderFaqTests(TestCase):
    """The FAQ says the minimum the store enforces (store_settings), never a hardcoded one."""

    def answer(self):
        html = self.client.get(reverse("ventas:landing")).content.decode()
        start = html.index("¿Cuál es el pedido mínimo?")
        return html[start : start + 400]

    def test_the_default_says_150_to_the_door_and_no_minimum_to_pick_up(self):
        answer = self.answer()

        self.assertIn("Para entrega a domicilio, $150.", answer)
        self.assertIn("Si pasas a recoger a la tienda no hay mínimo.", answer)

    def test_the_answer_follows_the_setting(self):
        StoreSettings.objects.create(
            id=1, min_order_pickup=Decimal("80.00"), min_order_delivery=Decimal("199.50")
        )

        answer = self.answer()

        self.assertIn("Para entrega a domicilio, $199.50.", answer)
        self.assertIn("Si pasas a recoger a la tienda, $80.", answer)
        self.assertNotIn("$150", answer)
