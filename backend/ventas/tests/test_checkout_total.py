"""The server-side total of a cart in the three ways to order (#3439 §5, T9 contract §2.1-2.3).

By weight (g, kg or lb), by price (grams = amount / price per kg) and by piece (a fixed price
per piece with its standard weight); piece-only products refuse grams and price; MXN or USD; the
zone fee or free shipping from an amount. Every number comes from `inventory.pricing.close_price`
and `order_total`: nothing the client sends enters the total.
"""

import json
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from inventory.models import Category, Product, Promotion, StoreCutSpec
from ventas import checkout_total
from ventas.checkout_total import QuoteRefused, quote_order
from ventas.models import DeliveryZone, ProductSize, ShopSettings, StoreSettings


class StubGateway:
    """What the total reads from the database functions: the exchange rate and the piece lots."""

    def __init__(self, status="ok", house_rate=Decimal("20.0000"), lots=()):
        self.status = status
        self.house_rate = house_rate
        self.lots = list(lots)
        self.fx_asked = 0

    def current_fx(self):
        self.fx_asked += 1
        rate = None if self.status == "missing" else self.house_rate
        return {"status": self.status, "house_rate": rate, "rate": rate}

    def open_lots(self):
        return self.lots


def make_catalogue():
    meat = Category.objects.create(name="Res", slug="res")
    pierna = Product.objects.create(
        category=meat,
        name="Pierna",
        price_per_kg=Decimal("300.00"),
        sale_modes=["money", "weight", "pieces"],
        stock=Decimal("10.000"),
        track_stock=True,
    )
    milanesa = Product.objects.create(
        category=meat,
        name="Milanesa de res 100 g",
        price_per_kg=Decimal("20.00"),
        price_unit="piece",
        stock=Decimal("60"),
        track_stock=True,
    )
    StoreCutSpec.objects.create(
        product=milanesa,
        avg_piece_weight_kg=Decimal("0.100"),
        piece_tolerance_kg=Decimal("0.005"),
    )
    return {"meat": meat, "pierna": pierna, "milanesa": milanesa}


class TotalCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.store = make_catalogue()
        cls.pierna = cls.store["pierna"]
        cls.milanesa = cls.store["milanesa"]
        cls.zone = DeliveryZone.objects.create(
            name="Centro", from_km=Decimal("0"), to_km=Decimal("5"), fee=Decimal("50.00")
        )

    def setUp(self):
        self.gateway = StubGateway()

    def quote(self, items, **options):
        return quote_order(items, gateway=self.gateway, **options)

    def refusal(self, items, **options):
        with self.assertRaises(QuoteRefused) as caught:
            self.quote(items, **options)
        return caught.exception


class ByWeightTests(TotalCase):
    def test_one_pound_is_priced_like_the_store_with_the_exact_factor(self):
        # Decision 2026-11-28: the SQL value is canonical (quote_line, 0.45359237 kg per lb, the
        # price on the exact kilos, rounded once to the cent). 1 lb at 300/kg = 136.08, not 136.20.
        quote = self.quote(
            [{"product_id": self.pierna.pk, "mode": "weight", "weight": "1", "unit": "lb"}]
        )

        line = quote.lines[0]
        self.assertEqual(line.weight_kg, Decimal("0.454"))
        self.assertEqual(line.total, Decimal("136.08"))
        self.assertEqual(quote.total_mxn, Decimal("136.08"))

    def test_half_a_kilo_and_grams(self):
        quote = self.quote(
            [
                {"product_id": self.pierna.pk, "mode": "weight", "weight": "0.5", "unit": "kg"},
            ]
        )
        self.assertEqual(quote.lines[0].weight_kg, Decimal("0.500"))
        self.assertEqual(quote.total_mxn, Decimal("150.00"))

        quote = self.quote([{"product_id": self.pierna.pk, "mode": "weight", "grams": 850}])
        self.assertEqual(quote.total_mxn, Decimal("255.00"))

    def test_grams_in_any_unit_round_half_up_to_the_gram(self):
        self.assertEqual(checkout_total.to_grams("1", "lb"), 454)
        self.assertEqual(checkout_total.to_grams("0.5", "kg"), 500)
        self.assertEqual(checkout_total.to_grams("250", "g"), 250)
        self.assertEqual(checkout_total.to_grams("1.0011", "lb"), 454)

    def test_a_weight_without_a_known_unit_is_refused(self):
        for unit in (None, "oz", ""):
            with self.subTest(unit=unit):
                line = {"product_id": self.pierna.pk, "mode": "weight", "weight": "1"}
                if unit is not None:
                    line["unit"] = unit
                self.assertEqual(self.refusal([line]).code, "invalid_items")


class ByPriceTests(TotalCase):
    def test_260_pesos_at_300_per_kilo_cut_867_grams(self):
        quote = self.quote([{"product_id": self.pierna.pk, "mode": "money", "amount": "260.00"}])

        self.assertEqual(quote.lines[0].weight_kg, Decimal("0.867"))
        self.assertEqual(quote.total_mxn, Decimal("260.00"))

    def test_an_amount_in_dollars_is_charged_in_dollars(self):
        quote = self.quote(
            [{"product_id": self.pierna.pk, "mode": "money", "amount": "10.00"}], currency="USD"
        )

        self.assertEqual(quote.lines[0].total, Decimal("200.00"))
        self.assertEqual(quote.total_mxn, Decimal("200.00"))
        self.assertEqual(quote.total_usd, Decimal("10.00"))
        self.assertEqual(quote.house_rate, Decimal("20.0000"))

    def test_dollars_without_a_valid_rate_are_refused(self):
        for status in ("stale", "missing"):
            with self.subTest(status=status):
                self.gateway = StubGateway(status=status)
                line = {"product_id": self.pierna.pk, "mode": "weight", "grams": 500}
                self.assertEqual(self.refusal([line], currency="USD").code, "fx_unavailable")

    def test_a_fresh_but_unusable_house_rate_cannot_quote_a_dollar_order(self):
        line = {"product_id": self.pierna.pk, "mode": "weight", "grams": 500}
        for rate in ("-1", "NaN", "Infinity", "0.00001"):
            with self.subTest(rate=rate):
                self.gateway = StubGateway(status="ok", house_rate=Decimal(rate))
                self.assertEqual(self.refusal([line], currency="USD").code, "fx_unavailable")

    def test_pesos_never_ask_for_the_rate(self):
        self.quote([{"product_id": self.pierna.pk, "mode": "weight", "grams": 500}])

        self.assertEqual(self.gateway.fx_asked, 0)


class ByPieceTests(TotalCase):
    def test_a_fixed_price_piece_takes_its_standard_weight(self):
        quote = self.quote([{"product_id": self.milanesa.pk, "mode": "pieces", "quantity": 3}])

        line = quote.lines[0]
        self.assertEqual(line.total, Decimal("60.00"))
        self.assertEqual(line.weight_kg, Decimal("0.300"))
        self.assertEqual(line.source, "fixed_piece")

    def test_a_piece_only_product_refuses_grams_and_price(self):
        for line in (
            {"product_id": self.milanesa.pk, "mode": "weight", "grams": 300},
            {"product_id": self.milanesa.pk, "mode": "money", "amount": "100.00"},
        ):
            with self.subTest(mode=line["mode"]):
                refusal = self.refusal([line])
                self.assertEqual(refusal.code, "sale_mode_not_allowed")
                self.assertEqual(refusal.line, 0)

    def test_a_standard_size_of_a_product_sold_by_the_kilo(self):
        size = ProductSize.objects.create(product=self.pierna, grams=340)

        quote = self.quote(
            [{"product_id": self.pierna.pk, "mode": "pieces", "quantity": 2, "size_id": size.pk}]
        )

        self.assertEqual(quote.lines[0].unit_price, Decimal("102.00"))
        self.assertEqual(quote.total_mxn, Decimal("204.00"))

    def test_a_size_with_a_fixed_price_is_quoted_at_that_price(self):
        # 500 g at the derived price would be $150.00; the owner priced the piece at $120.00.
        size = ProductSize.objects.create(
            product=self.pierna, grams=500, fixed_price=Decimal("120.00"), label="Medio kilo"
        )

        quote = self.quote(
            [{"product_id": self.pierna.pk, "mode": "pieces", "quantity": 2, "size_id": size.pk}]
        )

        self.assertEqual(quote.lines[0].unit_price, Decimal("120.00"))
        self.assertEqual(quote.total_mxn, Decimal("240.00"))

    def fixed_size(self):
        return ProductSize.objects.create(
            product=self.pierna, grams=500, fixed_price=Decimal("120.00")
        )

    def promote_pierna(self):
        now = timezone.now()
        Promotion.objects.create(
            product=self.pierna,
            kind="percent",
            value=Decimal("10"),
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(hours=1),
        )

    def test_a_promotion_takes_nothing_off_a_size_with_a_fixed_price(self):
        size = self.fixed_size()
        self.promote_pierna()

        quote = self.quote(
            [{"product_id": self.pierna.pk, "mode": "pieces", "quantity": 2, "size_id": size.pk}]
        )

        self.assertEqual(quote.total_mxn, Decimal("240.00"))
        shown = checkout_total.as_store_quote(quote)
        self.assertEqual(shown.lines[0].discount_mxn, Decimal("0.00"))

    def test_a_promotion_still_lowers_a_derived_size(self):
        size = ProductSize.objects.create(product=self.pierna, grams=340)
        self.promote_pierna()

        quote = self.quote(
            [{"product_id": self.pierna.pk, "mode": "pieces", "quantity": 2, "size_id": size.pk}]
        )

        # 340 g at 270/kg is 91.80, to the peso 92.00 (list: 102.00); 30.00/kg x 0.680 kg.
        self.assertEqual(quote.lines[0].unit_price, Decimal("92.00"))
        shown = checkout_total.as_store_quote(quote)
        self.assertEqual(shown.lines[0].discount_mxn, Decimal("20.40"))

    def test_the_store_quote_asks_the_database_the_same_number_of_times_for_any_number_of_lines(
        self,
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        sizes = [
            ProductSize.objects.create(
                product=self.pierna, grams=grams, fixed_price=Decimal("100.00") + grams
            )
            for grams in (300, 400, 500)
        ]

        def queries(chosen):
            quote = self.quote(
                [
                    {"product_id": self.pierna.pk, "mode": "pieces", "quantity": 1, "size_id": s.pk}
                    for s in chosen
                ]
            )
            with CaptureQueriesContext(connection) as captured:
                checkout_total.as_store_quote(quote)
            return len(captured)

        self.assertEqual(queries(sizes[:1]), queries(sizes))

    def test_a_dollar_order_with_a_fixed_price_size_is_the_fixed_price_over_the_house_rate(self):
        size = self.fixed_size()

        quote = self.quote(
            [{"product_id": self.pierna.pk, "mode": "pieces", "quantity": 2, "size_id": size.pk}],
            currency="USD",
        )

        # $240.00 MXN at the stub's house rate of 20.0000 is $12.00 USD.
        self.assertEqual(quote.total_mxn, Decimal("240.00"))
        shown = checkout_total.as_store_quote(quote)
        self.assertEqual(shown.total_usd, Decimal("12.00"))
        self.assertEqual(shown.lines[0].line_total_usd, Decimal("12.00"))

    def test_the_size_of_another_product_is_refused(self):
        other = Product.objects.create(
            category=self.store["meat"],
            name="Aguayon",
            price_per_kg=Decimal("280.00"),
            sale_modes=["weight", "pieces"],
        )
        size = ProductSize.objects.create(product=other, grams=340)

        refusal = self.refusal(
            [{"product_id": self.pierna.pk, "mode": "pieces", "quantity": 1, "size_id": size.pk}]
        )

        self.assertEqual(refusal.code, "sale_mode_not_allowed")


class ShapeTests(TotalCase):
    def test_fields_the_server_decides_are_refused(self):
        for extra in ({"total": "1.00"}, {"unit_price": "1.00"}, {"currency": "USD"}):
            with self.subTest(extra=extra):
                line = {"product_id": self.pierna.pk, "mode": "weight", "grams": 500, **extra}
                self.assertEqual(self.refusal([line]).code, "invalid_items")

    def test_a_unit_only_goes_with_a_weight(self):
        for line in (
            {"product_id": self.pierna.pk, "mode": "money", "amount": "100.00", "unit": "kg"},
            {"product_id": self.milanesa.pk, "mode": "pieces", "quantity": 1, "unit": "kg"},
        ):
            with self.subTest(mode=line["mode"]):
                self.assertEqual(self.refusal([line]).code, "invalid_items")

    def test_51_lines_are_refused_before_reading_any_product(self):
        lines = [{"product_id": self.pierna.pk, "mode": "weight", "grams": 1}] * 51

        with self.assertNumQueries(0):
            refusal = self.refusal(lines)

        self.assertEqual(refusal.code, "too_many_lines")

    def test_an_inactive_or_unknown_product_is_refused(self):
        Product.objects.filter(pk=self.pierna.pk).update(is_active=False)
        for product_id in (self.pierna.pk, 999_999):
            with self.subTest(product_id=product_id):
                refusal = self.refusal([{"product_id": product_id, "mode": "weight", "grams": 1}])
                self.assertEqual(refusal.code, "product_not_found")

    def test_an_unknown_currency_is_refused(self):
        line = {"product_id": self.pierna.pk, "mode": "weight", "grams": 500}
        self.assertEqual(self.refusal([line], currency="EUR").code, "invalid_currency")

    def test_a_promotion_in_force_lowers_the_price_per_kilo(self):
        now = timezone.now()
        Promotion.objects.create(
            product=self.pierna,
            kind="percent",
            value=Decimal("10"),
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(hours=1),
        )

        quote = self.quote([{"product_id": self.pierna.pk, "mode": "weight", "grams": 1000}])

        self.assertEqual(quote.total_mxn, Decimal("270.00"))


class DeliveryTests(TotalCase):
    LINE_300 = {"mode": "weight", "grams": 1000}  # $300.00 of pierna

    def line(self):
        return [{"product_id": self.pierna.pk, **self.LINE_300}]

    def deliver(self, **options):
        return self.quote(self.line(), delivery_type="delivery", zone_id=self.zone.pk, **options)

    def test_pickup_costs_nothing(self):
        quote = self.quote(self.line())

        self.assertIsNone(quote.delivery_fee_mxn)
        self.assertEqual(quote.total_mxn, Decimal("300.00"))

    def test_the_zone_fee_is_added(self):
        quote = self.deliver()

        self.assertEqual(quote.delivery_fee_mxn, Decimal("50.00"))
        self.assertEqual(quote.total_mxn, Decimal("350.00"))
        self.assertFalse(quote.free_shipping)

    def test_free_shipping_from_the_threshold(self):
        ShopSettings.objects.create(free_shipping_from_mxn=Decimal("300.00"))

        quote = self.deliver()

        self.assertEqual(quote.delivery_fee_mxn, Decimal("0.00"))
        self.assertTrue(quote.free_shipping)
        self.assertEqual(quote.total_mxn, Decimal("300.00"))

    def test_one_cent_below_the_threshold_pays_the_zone(self):
        ShopSettings.objects.create(free_shipping_from_mxn=Decimal("300.01"))

        quote = self.deliver()

        self.assertEqual(quote.delivery_fee_mxn, Decimal("50.00"))
        self.assertFalse(quote.free_shipping)

    def test_a_zone_that_is_not_offered_is_refused_even_with_free_shipping(self):
        ShopSettings.objects.create(free_shipping_from_mxn=Decimal("1.00"))
        closed = DeliveryZone.objects.create(
            name="Lejos",
            from_km=Decimal("5"),
            to_km=Decimal("9"),
            fee=Decimal("90.00"),
            is_active=False,
        )
        for zone_id in (closed.pk, 999_999, None, "1"):
            with self.subTest(zone_id=zone_id):
                refusal = self.refusal(self.line(), delivery_type="delivery", zone_id=zone_id)
                self.assertEqual(refusal.code, "out_of_range")

    def test_an_unknown_delivery_type_is_refused(self):
        refusal = self.refusal(self.line(), delivery_type="drone")
        self.assertEqual(refusal.code, "invalid_delivery_type")


class PayableTests(TotalCase):
    """F-32: what may be quoted but not paid. The quote says why, the payment refuses it."""

    def test_more_than_the_stock_never_blocks_the_payment(self):
        # Eduardo's rule 2: a sale is never refused for stock; the warning stays on the line.
        quote = self.quote([{"product_id": self.pierna.pk, "mode": "weight", "grams": 10_001}])

        self.assertNotIn("insufficient_stock", quote.blocking)
        self.assertTrue(quote.payable)
        self.assertIn("low_stock", quote.lines[0].warnings)

    def money(self, amount):
        return [{"product_id": self.pierna.pk, "mode": "money", "amount": amount}]

    def test_the_minimum_of_stripe(self):
        quote = self.quote(self.money("9.99"))
        self.assertIn("below_minimum_order", quote.blocking)
        self.assertTrue(self.quote(self.money("10.00")).payable)

    def test_the_store_minimum_follows_the_delivery_type(self):
        # The store rule of `_create_order` (20261113000002): store_settings, by delivery type.
        StoreSettings.objects.create(
            id=1, min_order_pickup=Decimal("0"), min_order_delivery=Decimal("150.00")
        )
        deliver = {"delivery_type": "delivery", "zone_id": self.zone.pk}

        below = self.quote(self.money("149.99"), **deliver)
        at = self.quote(self.money("150.00"), **deliver)
        pickup = self.quote(self.money("20.00"))

        # The fee ($50) does not count toward the minimum: 149.99 + 50 is still below it.
        self.assertEqual(below.total_mxn, Decimal("199.99"))
        self.assertIn("below_minimum_order", below.blocking)
        self.assertTrue(at.payable)
        self.assertTrue(pickup.payable)

    def test_a_pickup_minimum_applies_to_pickup(self):
        StoreSettings.objects.create(
            id=1, min_order_pickup=Decimal("80.00"), min_order_delivery=Decimal("150.00")
        )

        self.assertIn("below_minimum_order", self.quote(self.money("79.99")).blocking)
        self.assertTrue(self.quote(self.money("80.00")).payable)

    def test_without_a_row_the_table_defaults_apply(self):
        deliver = {"delivery_type": "delivery", "zone_id": self.zone.pk}

        self.assertIn("below_minimum_order", self.quote(self.money("149.99"), **deliver).blocking)
        self.assertTrue(self.quote(self.money("20.00")).payable)

    def test_the_minimum_of_shop_settings_no_longer_decides(self):
        ShopSettings.objects.create(order_min_mxn=Decimal("500.00"))

        self.assertTrue(self.quote(self.money("100.00")).payable)

    def test_the_minimum_in_dollars(self):
        quote = self.quote(
            [{"product_id": self.pierna.pk, "mode": "money", "amount": "0.49"}], currency="USD"
        )
        self.assertIn("below_minimum_order", quote.blocking)

    def test_the_maximum_of_the_store(self):
        ShopSettings.objects.create(order_max_mxn=Decimal("300.00"))

        quote = self.quote([{"product_id": self.pierna.pk, "mode": "money", "amount": "300.01"}])

        self.assertIn("above_maximum_order", quote.blocking)

    def test_a_line_of_pieces_over_the_weight_cap(self):
        ShopSettings.objects.create(max_line_weight_kg=Decimal("0.200"))

        quote = self.quote([{"product_id": self.milanesa.pk, "mode": "pieces", "quantity": 3}])

        self.assertIn("line_too_heavy", quote.blocking)


@override_settings(ROOT_URLCONF="ventas.tests.urls_payments")
class TotalEndpointTests(TotalCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        patcher = mock.patch("ventas.services.get_gateway", return_value=self.gateway)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.url = reverse("checkout:carrito_total")

    def post(self, body, client=None, **extra):
        client = client or self.client
        data = body if isinstance(body, str | bytes) else json.dumps(body)
        return client.post(self.url, data, content_type="application/json", **extra)

    def test_the_answer_is_the_json_contract(self):
        body = {
            "currency": "MXN",
            "delivery": {"type": "delivery", "zone_id": self.zone.pk},
            "items": [
                {"product_id": self.pierna.pk, "mode": "weight", "weight": "1", "unit": "kg"}
            ],
        }

        response = self.post(body)

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["currency"], "MXN")
        self.assertEqual(data["subtotal_mxn"], "300.00")
        self.assertEqual(data["delivery"]["fee_mxn"], "50.00")
        self.assertEqual(data["delivery"]["zone"], {"id": self.zone.pk, "name": "Centro"})
        self.assertFalse(data["delivery"]["free_shipping"])
        self.assertEqual(data["total_mxn"], "350.00")
        self.assertIsNone(data["total_usd"])
        self.assertTrue(data["payable"])
        self.assertEqual(data["blocking"], [])
        line = data["lines"][0]
        self.assertEqual(line["name"], "Pierna")
        self.assertEqual(line["total"], "300.00")
        self.assertEqual(line["weight_kg"], "1.000")

    def test_a_refusal_names_the_code_the_line_and_a_sentence(self):
        body = {"items": [{"product_id": self.milanesa.pk, "mode": "weight", "grams": 1}]}

        response = self.post(body)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "sale_mode_not_allowed")
        self.assertEqual(response.json()["line"], 0)
        self.assertEqual(response.json()["error"], "Este producto no se vende de esa forma.")

    def test_csrf_is_required(self):
        from django.test import Client

        strict = Client(enforce_csrf_checks=True)
        response = self.post({"items": []}, client=strict)

        self.assertEqual(response.status_code, 403)

    def test_only_post(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_broken_json_and_a_huge_body(self):
        self.assertEqual(self.post("{not json").status_code, 400)
        self.assertEqual(self.post(" " * (checkout_total.MAX_BODY_BYTES + 1)).status_code, 413)

    def test_the_limit_answers_429_before_reading_the_database(self):
        body = {"items": [{"product_id": self.pierna.pk, "mode": "weight", "grams": 500}]}
        with (
            mock.patch("ventas.views.carrito.throttle.too_many", return_value=True),
            self.assertNumQueries(0),
        ):
            response = self.post(body)

        self.assertEqual(response.status_code, 429)

    def test_without_items_it_totals_the_cart_of_the_session(self):
        session = self.client.session
        session["tienda_cart"] = [
            {
                "product_id": self.pierna.pk,
                "mode": "weight",
                "amount": "2",
                "unit": "kg",
                "thickness_in": None,
                "note": None,
            },
            {
                "product_id": self.milanesa.pk,
                "mode": "pieces",
                "amount": "2",
                "unit": None,
                "thickness_in": None,
                "note": None,
            },
        ]
        session.save()

        response = self.post({})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total_mxn"], "640.00")


class SessionLineTests(TestCase):
    def test_a_cart_line_of_the_session_becomes_a_line_of_close_price(self):
        cases = (
            ({"mode": "weight", "amount": "1.5", "unit": "kg"}, {"weight": "1.5", "unit": "kg"}),
            ({"mode": "money", "amount": "200", "unit": None}, {"amount": "200.00"}),
            ({"mode": "pieces", "amount": "3", "unit": None}, {"quantity": 3}),
        )
        for held, expected in cases:
            with self.subTest(mode=held["mode"]):
                line = checkout_total.from_session_line(
                    {"product_id": 7, "thickness_in": None, "note": None, **held}
                )
                self.assertEqual(line, {"product_id": 7, "mode": held["mode"], **expected})

    def test_a_money_amount_is_normalised_to_two_decimals(self):
        line = checkout_total.from_session_line(
            {"product_id": 7, "mode": "money", "amount": "200.5", "unit": None}
        )
        self.assertEqual(line["amount"], "200.50")


@override_settings(ROOT_URLCONF="ventas.tests.urls_payments")
class SessionPieceCountTests(TotalCase):
    """A piece count of the session cart is never truncated: "2.5" pieces is refused, not 2."""

    def setUp(self):
        super().setUp()
        cache.clear()
        patcher = mock.patch("ventas.services.get_gateway", return_value=self.gateway)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_corrupt_amount_in_the_session_is_refused_by_the_quote_not_a_server_error(self):
        # The session is data the browser once typed; a corrupt row must never raise a 500.
        for mode in ("money", "pieces"):
            for amount in ("abc", None, "", "1e30", ["1"], {"a": 1}):
                with self.subTest(mode=mode, amount=amount):
                    line = checkout_total.from_session_line(
                        {"product_id": self.pierna.pk, "mode": mode, "amount": amount, "unit": None}
                    )

                    with self.assertRaises(QuoteRefused) as caught:
                        self.quote([line])

                    self.assertEqual(caught.exception.code, "invalid_amount")

    def hold(self, amount):
        session = self.client.session
        session["tienda_cart"] = [
            {
                "product_id": self.milanesa.pk,
                "mode": "pieces",
                "amount": amount,
                "unit": None,
                "thickness_in": None,
                "note": None,
            }
        ]
        session.save()
        return self.client.post(
            reverse("checkout:carrito_total"), "{}", content_type="application/json"
        )

    def test_half_a_piece_is_refused(self):
        response = self.hold("2.5")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "invalid_amount")
        self.assertEqual(response.json()["line"], 0)

    def test_whole_pieces_still_total(self):
        response = self.hold("2")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total_mxn"], "40.00")

    def test_the_session_line_keeps_the_text_of_a_broken_count(self):
        line = checkout_total.from_session_line(
            {"product_id": 7, "mode": "pieces", "amount": "2.5", "unit": None}
        )
        self.assertEqual(line, {"product_id": 7, "mode": "pieces", "quantity": "2.5"})


@override_settings(ROOT_URLCONF="ventas.tests.urls_payments")
class LineCurrencyTests(TotalCase):
    """Rule 6: each money line keeps the currency it was typed in, converted with the panel's
    house rate, through the one quote of the server (Engram #3462: "10 USD = 10 MXN")."""

    def setUp(self):
        super().setUp()
        cache.clear()
        patcher = mock.patch("ventas.services.get_gateway", return_value=self.gateway)
        patcher.start()
        self.addCleanup(patcher.stop)

    def total(self, currency, *items):
        return self.client.post(
            reverse("checkout:carrito_total"),
            json.dumps({"currency": currency, "items": list(items)}),
            content_type="application/json",
        )

    def money(self, amount, amount_currency):
        return {
            "product_id": self.pierna.pk,
            "mode": "money",
            "amount": amount,
            "amount_currency": amount_currency,
        }

    def test_ten_dollars_are_ten_times_the_panel_rate_in_pesos(self):
        response = self.total("MXN", self.money("10.00", "USD"))

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["lines"][0]["total"], "200.00")
        self.assertEqual(response.json()["total_mxn"], "200.00")

    def test_a_peso_line_stays_in_pesos_in_a_dollar_cart(self):
        response = self.total("USD", self.money("300.00", "MXN"))

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["total_mxn"], "300.00")
        self.assertEqual(response.json()["total_usd"], "15.00")

    def test_both_currencies_live_in_one_cart(self):
        response = self.total("MXN", self.money("10.00", "USD"), self.money("100.00", "MXN"))

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["total_mxn"], "300.00")

    def test_a_dollar_line_without_a_fresh_rate_is_refused(self):
        self.gateway = StubGateway(status="stale")
        with mock.patch("ventas.services.get_gateway", return_value=self.gateway):
            response = self.total("MXN", self.money("10.00", "USD"))

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "fx_unavailable")

    def test_a_line_without_its_currency_is_read_in_the_cart_currency(self):
        # The existing JSON contract still holds for a client that names no line currency.
        line = {"product_id": self.pierna.pk, "mode": "money", "amount": "10.00"}

        response = self.total("USD", line)

        self.assertEqual(response.json()["total_mxn"], "200.00")

    def test_the_cart_of_the_session_keeps_the_currency_of_the_sheet(self):
        self.gateway.quote_cart = mock.Mock()  # the store accepts the line
        added = self.client.post(
            reverse("ventas:tienda_agregar", args=[self.pierna.pk]),
            {"mode": "money", "amount": "10", "currency": "USD"},
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(added.status_code, 200, added.content)
        self.assertEqual(self.client.session["tienda_cart"][0]["amount_currency"], "USD")

        response = self.client.post(
            reverse("checkout:carrito_total"),
            json.dumps({"currency": "MXN"}),
            content_type="application/json",
        )

        self.assertEqual(response.json()["total_mxn"], "200.00")


@override_settings(ROOT_URLCONF="ventas.tests.urls_payments")
class WholePiecesTests(TotalCase):
    """Rule 5: pieces are whole; the server refuses 2.5 pieces on every way in."""

    def setUp(self):
        super().setUp()
        cache.clear()
        patcher = mock.patch("ventas.services.get_gateway", return_value=self.gateway)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_two_and_a_half_pieces_are_refused_by_the_total(self):
        response = self.client.post(
            reverse("checkout:carrito_total"),
            json.dumps(
                {"items": [{"product_id": self.milanesa.pk, "mode": "pieces", "quantity": 2.5}]}
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "invalid_amount")

    def test_two_and_a_half_pieces_never_reach_the_cart(self):
        self.gateway.quote_cart = mock.Mock()
        response = self.client.post(
            reverse("ventas:tienda_agregar", args=[self.milanesa.pk]),
            {"mode": "pieces", "amount": "2.5"},
            HTTP_ACCEPT="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertNotIn("tienda_cart", self.client.session)
