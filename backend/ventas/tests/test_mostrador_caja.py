"""Tests of the cash register (`/panel/ventas/nueva/` with its island): search, quote, charge.

Everything goes through the public interface (the Django test client). The prices are the
store's quote, which the double of the Postgres functions applies; the client never sets one.
"""

import json
import uuid
from decimal import Decimal
from unittest import mock

from django.db import models
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from inventory.models import Product
from order_manager.models import Order
from panel.tests import sign_in_as_panel_admin
from ventas.checkout_total import usd_total
from ventas.models import PanelOrder, ShopSettings
from ventas.puntos_telefono import AwardResult
from ventas.tests.support import SalesTestCase

AWARD = "ventas.views.mostrador.award_phone_points"
PHONE = "4441234567"


def post_json(client, name, payload, **extra):
    return client.post(
        reverse(name), data=json.dumps(payload), content_type="application/json", **extra
    )


ORDER = {
    "customer_name": "",
    "customer_phone": "",
    "delivery_type": "pickup",
    "delivery_address": "",
    "channel": "mostrador",
    "payment_method": "efectivo",
    "notes": "",
    "currency": "MXN",
}


class SearchTests(SalesTestCase):
    url = "/panel/ventas/caja/buscar/"

    def test_it_finds_catalogue_products_by_name(self):
        response = self.client.get(self.url, {"q": "bis"})

        self.assertEqual(response.status_code, 200)
        (hit,) = response.json()["results"]
        self.assertEqual(hit["id"], self.store["bistec"].pk)
        self.assertEqual(hit["name"], "Bistec")
        self.assertEqual(hit["price_per_kg"], "200.00")
        self.assertIn("weight", hit["sale_modes"])

    def test_what_is_called_like_that_goes_before_what_only_mentions_it(self):
        mention = self.store["bistec"]
        mention.name, mention.description = "Asado listo", "Para asar: rib eye y arrachera."
        mention.save(update_fields=["name", "description"])
        named = self.store["molida"]
        named.name = "Rib Eye"
        named.save(update_fields=["name"])

        names = [hit["name"] for hit in self.client.get(self.url, {"q": "rib"}).json()["results"]]

        self.assertEqual(names, ["Rib Eye", "Asado listo"])

    def test_one_character_is_not_a_search(self):
        response = self.client.get(self.url, {"q": "b"})

        self.assertEqual(response.json()["results"], [])

    def test_it_never_returns_more_than_eight(self):
        for number in range(12):
            Product.objects.create(
                category=self.store["meat"], name=f"Corte {number}", price_per_kg=Decimal("10")
            )

        response = self.client.get(self.url, {"q": "corte"})

        self.assertEqual(len(response.json()["results"]), 8)

    def test_a_visitor_without_a_panel_session_is_sent_to_the_bridge(self):
        response = Client().get(self.url, {"q": "bis"})

        self.assertEqual(response.status_code, 302)


class ChargeTests(SalesTestCase):
    def line(self, key="bistec", **changes):
        return {
            "product_id": self.store[key].pk,
            "mode": "weight",
            "amount": "500",
            "unit": "g",
            "thickness_in": None,
            "note": "",
            **changes,
        }

    def charge(self, lines=None, client=None, **order):
        payload = {"lines": lines if lines is not None else [self.line()], **ORDER, **order}
        return post_json(client or self.client, "ventas:caja_cobrar", payload)

    def test_a_sale_by_grams_gets_the_price_of_the_server(self):
        response = self.charge([self.line(price="1.00", total="0.01")])

        self.assertEqual(response.status_code, 200)
        (order,) = self.gateway.orders
        self.assertEqual(order["items"][0]["amount"], "500")
        self.assertNotIn("price", order["items"][0])
        quote = self.gateway.quote_cart(order["items"], "MXN")
        self.assertEqual(quote.total_mxn, Decimal("100.00"))
        self.assertIn("order_url", response.json())

    def test_the_sale_leaves_its_ticket_and_its_order(self):
        self.charge([self.line(amount="500"), self.line("molida", amount="1", unit="kg")])

        sale = PanelOrder.objects.get()
        order = Order.objects.get()
        self.assertEqual((order.supabase_order_id, order.total), (sale.pk, sale.total_mxn))
        self.assertEqual(order.cart.user.username, str(self.admin_id))
        kept = {item.product_id: str(item.quantity) for item in order.cart.cartitem_set.all()}
        self.assertEqual(kept, {self.store["bistec"].pk: "0.500", self.store["molida"].pk: "1.000"})

    def test_a_ticket_that_was_not_charged_leaves_no_order(self):
        self.charge([self.line(amount="0")])

        self.assertFalse(Order.objects.exists())

    def test_a_sale_by_piece_gets_the_price_of_the_server(self):
        response = self.charge([self.line(mode="pieces", amount="2", unit=None, price="0.01")])

        self.assertEqual(response.status_code, 200)
        (order,) = self.gateway.orders
        self.assertEqual(self.gateway.quote_cart(order["items"], "MXN").total_mxn, Decimal("60.00"))

    def test_the_quote_endpoint_returns_the_total_of_the_server(self):
        response = post_json(
            self.client,
            "ventas:caja_cotizar",
            {"lines": [self.line(total="0.01")], "currency": "MXN"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decimal(response.json()["total_mxn"]), Decimal("100.00"))

    def test_the_answer_of_a_charge_brings_the_numbers_the_ticket_prints(self):
        lines = [self.line(), self.line("molida", amount="1", unit="kg")]
        quoted = post_json(
            self.client, "ventas:caja_cotizar", {"lines": lines, "currency": "MXN"}
        ).json()

        charged = self.charge(lines).json()

        self.assertEqual(charged["quote"], quoted)
        sale = PanelOrder.objects.get()
        self.assertEqual(Decimal(charged["quote"]["total_mxn"]), sale.total_mxn)

    def test_the_customer_is_optional(self):
        response = self.charge(customer_name="", customer_phone="")

        self.assertEqual(response.status_code, 200)
        (order,) = self.gateway.orders
        self.assertTrue(order["customer_name"])

    def test_the_address_is_required_only_for_delivery(self):
        refused = self.charge(delivery_type="delivery", delivery_address="")
        accepted_pickup = self.charge(delivery_type="pickup", delivery_address="")
        accepted_delivery = self.charge(delivery_type="delivery", delivery_address="Calle 1")

        self.assertEqual(refused.status_code, 422)
        self.assertIn("delivery_address", refused.json()["errors"])
        self.assertEqual(accepted_pickup.status_code, 200)
        self.assertEqual(accepted_delivery.status_code, 200)

    def test_an_empty_ticket_is_refused(self):
        response = self.charge(lines=[])

        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.gateway.orders, [])

    def test_a_bad_line_says_which_field_failed(self):
        response = self.charge([self.line(mode="weight", unit="")])

        self.assertEqual(response.status_code, 422)
        self.assertIn("lines", response.json()["errors"])

    def test_the_ledger_replaces_the_loyalty_note_of_the_order(self):
        with mock.patch(AWARD, return_value=AwardResult("not_eligible")):
            self.charge(notes="Sin grasa", wants_points=True, customer_phone=PHONE)

        (order,) = self.gateway.orders
        self.assertEqual(order["notes"], "Sin grasa")

    def test_the_points_are_awarded_once_with_the_total_of_the_server(self):
        result = AwardResult("awarded_to_phone", 5)
        with mock.patch(AWARD, return_value=result) as award:
            response = self.charge(wants_points=True, customer_phone="444 123 4567")

        self.assertEqual(response.status_code, 200)
        award.assert_called_once()
        args, kwargs = award.call_args
        self.assertEqual(args[1], "444 123 4567")
        self.assertEqual(args[2], Decimal("100.00"))
        self.assertIsInstance(args[2], Decimal)
        self.assertIsNone(kwargs["find_account"])
        self.assertTrue(kwargs["staff_ref"])
        self.assertEqual(response.json()["points"], {"outcome": "awarded_to_phone", "points": 5})

    def test_no_request_or_no_phone_awards_nothing(self):
        with mock.patch(AWARD) as award:
            first = self.charge(wants_points=False, customer_phone=PHONE)
            second = self.charge(wants_points=True, customer_phone="")

        award.assert_not_called()
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertNotIn("points", first.json())

    def test_a_failed_award_never_undoes_the_sale_and_never_logs_the_phone(self):
        with (
            mock.patch(AWARD, side_effect=RuntimeError("boom 4441234567")),
            self.assertLogs("ventas.mostrador", level="WARNING") as logs,
        ):
            response = self.charge(wants_points=True, customer_phone=PHONE)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.gateway.orders), 1)
        self.assertIn("order_url", response.json())
        self.assertEqual(response.json()["points"], {"outcome": "failed", "points": 0})
        self.assertNotIn("4441234567", "\n".join(logs.output))
        self.assertIn("67", "\n".join(logs.output))
        self.assertNotIn("4441234567", response.content.decode())

    def test_the_response_never_carries_the_phone(self):
        with mock.patch(AWARD, return_value=AwardResult("awarded_to_phone", 5)):
            response = self.charge(wants_points=True, customer_phone=PHONE)

        self.assertNotIn(PHONE, response.content.decode())

    def test_csrf_is_enforced(self):
        strict = Client(enforce_csrf_checks=True)
        sign_in_as_panel_admin(strict)

        response = self.charge(client=strict)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.gateway.orders, [])

    def test_a_visitor_is_refused(self):
        response = self.charge(client=Client())

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.gateway.orders, [])


class CustomerLookupTests(SalesTestCase):
    url_name = "ventas:caja_cliente"

    def test_it_finds_a_customer_of_earlier_orders_by_phone(self):
        post_json(
            self.client,
            "ventas:caja_cobrar",
            {
                "lines": [
                    {
                        "product_id": self.store["bistec"].pk,
                        "mode": "weight",
                        "amount": "1",
                        "unit": "kg",
                    }
                ],
                **ORDER,
                "customer_name": "María López",
                "customer_phone": "444 123 4567",
            },
        )

        response = post_json(self.client, self.url_name, {"phone": "444 123"})

        (hit,) = response.json()["results"]
        self.assertEqual(hit["name"], "María López")
        self.assertEqual(hit["phone"], "444 123 4567")

    def test_an_earlier_order_without_a_name_does_not_break_the_search(self):
        order = PanelOrder(
            order_id=uuid.uuid4(),
            channel="online",
            status="delivered",
            delivery_type="pickup",
            customer_name=None,
            customer_phone="4441234567",
            lines=[],
            total_mxn=Decimal("0"),
            created_at=timezone.now(),
        )
        models.Model.save(order, force_insert=True)

        response = post_json(self.client, self.url_name, {"phone": "444 123"})

        self.assertEqual(response.json()["results"], [{"name": "", "phone": "4441234567"}])

    def test_a_short_phone_returns_nothing(self):
        response = post_json(self.client, self.url_name, {"phone": "44"})

        self.assertEqual(response.json()["results"], [])

    def test_the_phone_is_never_read_from_the_address(self):
        response = self.client.get(reverse(self.url_name), {"phone": "444 123"})

        self.assertEqual(response.status_code, 405)

    def test_a_visitor_is_refused(self):
        response = post_json(Client(), self.url_name, {"phone": "4441234"})

        self.assertEqual(response.status_code, 302)


class DollarTicketTests(SalesTestCase):
    """«Cobrar en USD»: the ticket is charged in dollars and what the cashier types is still pesos.

    `create_order_staff` reads a money amount in the currency of the order, so 1,500 pesos of a
    ticket in dollars were sold as 1,500 dollars.
    """

    def setUp(self):
        super().setUp()
        self.lines = [
            {"product_id": self.store["bistec"].pk, "mode": "money", "amount": "1,500"},
            {
                "product_id": self.store["molida"].pk,
                "mode": "weight",
                "amount": "1",
                "unit": "kg",
            },
        ]
        self.by_weight = self.store["molida"].price_per_kg

    def quote(self, currency):
        answer = post_json(
            self.client, "ventas:caja_cotizar", {"lines": self.lines, "currency": currency}
        )
        self.assertEqual(answer.status_code, 200, answer.content)
        return answer.json()

    def test_pesos_are_quoted_as_pesos_whatever_the_ticket_is_charged_in(self):
        pesos, dollars = self.quote("MXN"), self.quote("USD")

        self.assertEqual(Decimal(pesos["total_mxn"]), 1500 + self.by_weight)
        self.assertIsNone(pesos["total_usd"])
        # To the cent of a dollar: an amount cannot be charged finer than that.
        self.assertAlmostEqual(
            Decimal(dollars["total_mxn"]), Decimal(pesos["total_mxn"]), delta=Decimal("0.10")
        )
        self.assertAlmostEqual(
            Decimal(dollars["total_usd"]),
            usd_total(Decimal(pesos["total_mxn"]), self.gateway.house_rate()),
            delta=Decimal("0.01"),
        )

    def test_the_order_is_born_with_what_was_quoted(self):
        quote = self.quote("USD")

        sale = post_json(
            self.client, "ventas:caja_cobrar", {**ORDER, "currency": "USD", "lines": self.lines}
        )

        self.assertEqual(sale.status_code, 200, sale.content)
        order = PanelOrder.objects.get()
        self.assertEqual(order.currency, "USD")
        self.assertEqual(str(order.total_mxn), quote["total_mxn"])
        self.assertAlmostEqual(order.total_usd, Decimal(quote["total_usd"]), delta=Decimal("0.01"))

    def test_the_plain_page_sells_pesos_as_pesos_too(self):
        bistec = self.store["bistec"]
        self.client.post(
            reverse("ventas:carrito_agregar", args=[bistec.pk]),
            {"mode": "money", "amount": "300", "unit": "", "thickness_in": "", "note": ""},
        )
        page = self.client.get(reverse("ventas:nueva"), {"currency": "USD"})
        self.assertContains(page, "$300.00 MXN")

        self.client.post(
            reverse("ventas:procesar"), {**ORDER, "customer_name": "Ana", "currency": "USD"}
        )

        order = PanelOrder.objects.get()
        self.assertAlmostEqual(order.total_mxn, Decimal("300"), delta=Decimal("0.10"))


class OutOfTheOrdinaryTests(SalesTestCase):
    """A slip of the finger at the counter: 150 kg for 1.50 was charged without a word (P3).

    The limits are the ones of Ajustes › Pedidos. The counter may sell more than them (a customer
    who buys for a party), so nothing is refused: the cashier is asked to look at it once.
    """

    def setUp(self):
        super().setUp()
        ShopSettings.objects.create(
            order_max_mxn=Decimal("20000"), max_line_weight_kg=Decimal("30")
        )

    def lines(self, amount, mode="weight"):
        unit = "kg" if mode == "weight" else None
        return [
            {"product_id": self.store["bistec"].pk, "mode": mode, "amount": amount, "unit": unit}
        ]

    def checks(self, amount, mode="weight"):
        return post_json(
            self.client, "ventas:caja_cotizar", {"lines": self.lines(amount, mode)}
        ).json()["checks"]

    def test_a_line_over_the_weight_and_a_ticket_over_the_total_are_pointed_out(self):
        self.assertEqual(
            self.checks("150"),
            [
                "Bistec: 150 kg en una línea. Lo normal es hasta 30 kg.",
                "El ticket suma $30,000.00. Lo normal es hasta $20,000.00.",
            ],
        )

    def test_the_weight_counts_however_the_line_was_asked_for(self):
        self.assertEqual(len(self.checks("7000", mode="money")), 1)  # 35 kg
        self.assertEqual(len(self.checks("400", mode="pieces")), 1)  # 60 kg

    def test_an_ordinary_ticket_has_nothing_to_check(self):
        self.assertEqual(self.checks("30"), [])

    def test_without_limits_in_ajustes_there_is_nothing_to_check(self):
        ShopSettings.objects.all().delete()

        self.assertEqual(self.checks("150"), [])

    def test_no_line_goes_over_a_thousand_kilos_looked_at_or_not(self):
        ticket = {**ORDER, "lines": self.lines("999999"), "reviewed": True}

        for name in ("ventas:caja_cotizar", "ventas:caja_cobrar"):
            with self.subTest(name=name):
                answer = post_json(self.client, name, ticket)

                self.assertEqual(answer.status_code, 422)
                self.assertIn("La cantidad no es válida", answer.json()["errors"]["lines"])
        self.assertEqual(self.gateway.orders, [])

    def test_the_charge_waits_until_the_cashier_looked_at_it(self):
        ticket = {**ORDER, "lines": self.lines("150")}

        refused = post_json(self.client, "ventas:caja_cobrar", ticket)
        self.assertEqual(refused.status_code, 409)
        self.assertEqual(len(refused.json()["checks"]), 2)
        self.assertEqual(self.gateway.orders, [])

        accepted = post_json(self.client, "ventas:caja_cobrar", {**ticket, "reviewed": True})
        self.assertEqual(accepted.status_code, 200)
        self.assertTrue(accepted.json()["ok"])

    def test_only_a_plain_yes_counts_as_looked_at(self):
        for reviewed in ("true", 1, "si", None):
            with self.subTest(reviewed=reviewed):
                ticket = {**ORDER, "lines": self.lines("150"), "reviewed": reviewed}

                self.assertEqual(
                    post_json(self.client, "ventas:caja_cobrar", ticket).status_code, 409
                )
