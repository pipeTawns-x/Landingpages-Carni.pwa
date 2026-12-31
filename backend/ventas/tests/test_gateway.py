"""Tests of the gateway: the double against the shared cases, and the real one against a cursor.

The real gateway runs Postgres functions that SQLite does not have, so what can be proved here is
how it talks: which function, with which parameters, how it reads the answer and how it turns a
`RAISE EXCEPTION` of the store into an error the views know. The numbers themselves are proved by
the double (which applies `cotizacion-casos.json`) and by the SQL tests that read the same file.
"""

import json
import uuid
from decimal import Decimal

from django.db import InternalError, ProgrammingError
from django.test import SimpleTestCase

from ventas import domain
from ventas.services import (
    ERROR_CODES,
    GatewayError,
    GatewayFunctionMissing,
    GatewayUnavailable,
    PostgresGateway,
    get_gateway,
)
from ventas.tests.support import CASES, FakeGateway, RecordingCursor, gateway_over

IDS = {"bistec": 1, "molida": 2, "camiseta": 3}


def line_for(case):
    entry = case["entrada"]
    return {
        "product_id": IDS[case["producto"]],
        "mode": entry["mode"],
        "amount": entry["amount"],
        "unit": entry.get("unit"),
        "thickness_in": entry.get("thickness_in"),
        "note": None,
    }


def gateway_for(case):
    age = case.get("fx", CASES["fx"])["dias_de_antiguedad"]
    promos = {IDS[case["producto"]]: case["promo"]} if "promo" in case else None
    return FakeGateway.from_cases(IDS, fx_age_days=age, promos=promos)


class DoubleAppliesTheSharedCasesTests(SimpleTestCase):
    """If the double drifts from the file, every view test that leans on it would lie."""

    def test_every_case_with_a_result_gives_the_numbers_of_the_file(self):
        cases = [case for case in CASES["casos"] if "esperado" in case]
        # The cases file has 12 cases with a result and 6 with an error (18 in all).
        self.assertGreaterEqual(len(cases), 12)
        for case in cases:
            with self.subTest(case=case["id"]):
                quote = gateway_for(case).quote_cart([line_for(case)], case["entrada"]["currency"])
                got, expected = quote.lines[0], case["esperado"]

                self.assertEqual(str(got.quantity_kg), expected["quantity_kg"])
                self.assertEqual(got.pieces, expected["pieces"])
                self.assertEqual(str(got.unit_price), expected["unit_price"])
                self.assertEqual(str(got.line_total_mxn), expected["line_total_mxn"])
                self.assertEqual(str(got.discount_mxn), expected["discount_mxn"])
                if "total_usd" in expected:
                    self.assertEqual(str(got.line_total_usd), expected["total_usd"])

    def test_every_case_with_an_error_is_refused_with_its_code(self):
        cases = [case for case in CASES["casos"] if "error" in case]
        self.assertGreaterEqual(len(cases), 5)
        for case in cases:
            with self.subTest(case=case["id"]), self.assertRaises(GatewayError) as caught:
                gateway_for(case).quote_cart([line_for(case)], case["entrada"]["currency"])
            self.assertEqual(caught.exception.code, case["error"])

    def test_the_total_of_a_cart_is_the_sum_of_its_lines(self):
        cases = {case["id"]: case for case in CASES["casos"]}
        items = [line_for(cases["peso-1lb-bistec"]), line_for(cases["dinero-50-molida"])]

        quote = gateway_for(cases["peso-1lb-bistec"]).quote_cart(items, "MXN")

        self.assertEqual(quote.total_mxn, Decimal("140.72"))


class ErrorCodesTests(SimpleTestCase):
    def test_the_codes_are_the_ones_the_store_raises(self):
        self.assertEqual(
            sorted(ERROR_CODES),
            sorted(
                [
                    "sale_mode_not_allowed",
                    "invalid_amount",
                    "fx_unavailable",
                    "product_not_found",
                    "insufficient_stock",
                    "invalid_transition",
                    "refund_under_way",
                    "too_many_lines",
                    "too_many_pending",
                    "not_authenticated",
                    "invalid_items",
                    "invalid_currency",
                    "invalid_delivery_type",
                    "notes_too_long",
                    "order_not_found",
                    "invalid_status",
                    "below_minimum_order",
                    "invalid_address",
                    "address_too_long",
                    "invalid_channel",
                    "invalid_customer_name",
                    "invalid_customer_phone",
                    "invalid_payment_method",
                    "invalid_staff_ref",
                    "below_minimum_quantity",
                    "note_too_long",
                    "reason_required",
                    # 20261126000001 (stock per product) and 20261126000002 (payments).
                    "order_not_pending",
                    "amount_mismatch",
                    "invalid_expiry",
                    "payment_not_found",
                    "session_already_set",
                    "invalid_provider",
                    "unit_mismatch",
                    "same_product",
                    # 20261126000003 (the Checkout order).
                    "invalid_customer",
                    # 20261128000001 (the order is born paid: the checkout attempt).
                    "invalid_session",
                    "attempt_not_found",
                    # 20261128000003 (availability per product).
                    "invalid_availability",
                    "invalid_time",
                    "product_unavailable",
                    # 20261128000005 (refunds).
                    "no_card_payment",
                    "refund_exceeds_payment",
                    # 20261126000002 §6 (the delivery code).
                    "order_not_payable",
                    # 20261128000010 (loyalty).
                    "invalid_name",
                    "duplicate_tier",
                    "tier_not_found",
                    "customer_not_found",
                    "insufficient_points",
                    "invalid_rate",
                    # 20261230000003 (suppliers).
                    "invalid_supplier",
                    "supplier_not_found",
                ]
            ),
        )

    def test_every_code_has_a_message_for_the_staff(self):
        for code in ERROR_CODES:
            with self.subTest(code=code):
                self.assertTrue(domain.ERROR_MESSAGES[code].strip())

    def test_a_code_nobody_wrote_a_message_for_still_gets_a_generic_one(self):
        self.assertEqual(domain.message_for("a_new_rule"), domain.GENERIC_REFUSAL)
        self.assertEqual(
            domain.message_for("invalid_amount"), domain.ERROR_MESSAGES["invalid_amount"]
        )


class RaisedByTheStore(Exception):
    """Stands for the psycopg error of a `RAISE EXCEPTION` (SQLSTATE P0001)."""

    sqlstate = "P0001"


class MissingFunction(Exception):
    """Stands for the psycopg `UndefinedFunction` error (SQLSTATE 42883)."""

    sqlstate = "42883"


QUOTE = {
    "lines": [
        {
            "product_id": 1,
            "sale_mode": "weight",
            "quantity_kg": "0.454",
            "pieces": None,
            "unit_price": "200.00",
            "line_total_mxn": "90.72",
            "discount_mxn": "0.00",
            "line_total_usd": None,
            "warnings": ["low_stock"],
        }
    ],
    "total_mxn": "90.72",
    "total_usd": None,
    "currency": "MXN",
    "fx": None,
}
LINE = {"product_id": 1, "mode": "weight", "amount": "1", "unit": "lb", "thickness_in": None}


class PostgresGatewayTests(SimpleTestCase):
    def open_gateway(self, **cursor_args):
        cursor = RecordingCursor(**cursor_args)
        gateway, patcher = gateway_over(cursor)
        self.addCleanup(patcher.stop)
        return gateway, cursor

    def test_a_purchase_and_its_supplier_are_written_in_one_statement(self):
        gateway, cursor = self.open_gateway(result=7)

        self.assertEqual(gateway.register_purchase(1, "10", "800", "", "ana", "Rastro"), 7)
        gateway.register_lot(1, 20, "1.8", "900", "bolsa", "ana", "")
        gateway.rename_supplier(3, "Rastro Municipal")

        (purchase, first), (lot, second), (rename, third) = cursor.calls
        self.assertIn("public.register_source_entry", purchase)
        self.assertEqual(first, [1, "10", "800", "Rastro", None, "ana"])
        self.assertIn("public.set_lot_supplier(public.register_lot(", lot)
        self.assertEqual(second, [1, 20, "1.8", "900", "bolsa", "ana", None])
        self.assertIn("public.rename_supplier", rename)
        self.assertEqual(third, [3, "Rastro Municipal"])
        for sql, params in cursor.calls:
            self.assertEqual(sql.count("%s"), len(params))

    def test_quote_cart_calls_the_function_with_the_cart_and_the_currency_as_parameters(self):
        gateway, cursor = self.open_gateway(result=json.dumps(QUOTE))

        gateway.quote_cart([LINE], "MXN")

        ((sql, params),) = cursor.calls
        self.assertIn("public.quote_cart", sql)
        self.assertEqual(sql.count("%s"), 2)
        self.assertEqual(json.loads(params[0]), [LINE])
        self.assertEqual(params[1], "MXN")

    def test_quote_cart_reads_the_money_as_decimals_and_keeps_the_warnings(self):
        gateway, _ = self.open_gateway(result=json.dumps(QUOTE))

        quote = gateway.quote_cart([LINE], "MXN")

        self.assertEqual(quote.total_mxn, Decimal("90.72"))
        self.assertIsNone(quote.total_usd)
        self.assertIsNone(quote.fx)
        line = quote.lines[0]
        self.assertEqual(
            (line.product_id, line.sale_mode, line.quantity_kg, line.unit_price),
            (1, "weight", Decimal("0.454"), Decimal("200.00")),
        )
        self.assertEqual((line.line_total_mxn, line.discount_mxn), (Decimal("90.72"), Decimal("0")))
        self.assertEqual(line.warnings, ["low_stock"])

    def test_quote_cart_accepts_a_driver_that_already_decoded_the_json(self):
        gateway, _ = self.open_gateway(result=QUOTE)

        self.assertEqual(gateway.quote_cart([LINE], "MXN").total_mxn, Decimal("90.72"))

    def test_the_fx_of_a_dollar_quote_is_kept(self):
        usd = {**QUOTE, "currency": "USD", "total_usd": "4.98", "fx": {"rate": "18.61"}}
        gateway, _ = self.open_gateway(result=json.dumps(usd))

        quote = gateway.quote_cart([LINE], "USD")

        self.assertEqual(quote.total_usd, Decimal("4.98"))
        self.assertEqual(quote.fx["rate"], "18.61")

    def test_a_rule_of_the_store_becomes_a_gateway_error_with_its_code(self):
        for code in ERROR_CODES:
            for message in (f"{code}: detail for the staff", f"ERROR: P0001 {code} (CONTEXT)"):
                with self.subTest(message=message):
                    # psycopg raises a RAISE EXCEPTION with SQLSTATE P0001 (GGA: only that is a
                    # rule; see OnlyRulesBecomeGatewayErrorsTests).
                    error = InternalError(message)
                    error.__cause__ = RaisedByTheStore(message)
                    gateway, _ = self.open_gateway(error=error)

                    with self.assertRaises(GatewayError) as caught:
                        gateway.quote_cart([LINE], "MXN")

                    self.assertEqual(caught.exception.code, code)

    def test_a_rule_with_a_code_this_code_does_not_know_is_still_a_rule_of_the_store(self):
        error = InternalError("a_new_rule: detail")
        error.__cause__ = RaisedByTheStore("a_new_rule: detail")
        gateway, _ = self.open_gateway(error=error)

        with self.assertRaises(GatewayError) as caught:
            gateway.quote_cart([LINE], "MXN")

        self.assertEqual(caught.exception.code, "a_new_rule")

    def test_any_other_database_failure_is_unavailable_and_says_nothing_of_the_cause(self):
        gateway, _ = self.open_gateway(error=InternalError("password for role django is secret"))

        with (
            self.assertLogs("ventas.services", level="ERROR"),
            self.assertRaises(GatewayUnavailable) as caught,
        ):
            gateway.quote_cart([LINE], "MXN")

        self.assertNotIn("secret", str(caught.exception))

    def test_create_order_staff_sends_every_value_as_a_parameter_and_returns_the_id(self):
        new_id = uuid.uuid4()
        gateway, cursor = self.open_gateway(result=new_id)
        hostile = "Robert'); DROP TABLE orders;--"

        result = gateway.create_order_staff(
            items=[LINE],
            customer_name=hostile,
            customer_phone="4441234567",
            delivery_type="delivery",
            delivery_address={"address": "Calle 1"},
            notes="sin grasa",
            channel="whatsapp",
            currency="USD",
            payment_method="efectivo",
            staff_ref="staff-1",
        )

        self.assertEqual(result, new_id)
        ((sql, params),) = cursor.calls
        self.assertIn("public.create_order_staff", sql)
        self.assertNotIn("DROP TABLE", sql)
        self.assertEqual(sql.count("%s"), 10)
        self.assertEqual(json.loads(params[0]), [LINE])
        self.assertIn(hostile, params)
        self.assertEqual(json.loads(params[4]), {"address": "Calle 1"})
        self.assertEqual(
            [
                params[1],
                params[2],
                params[3],
                params[5],
                params[6],
                params[7],
                params[8],
                params[9],
            ],
            [
                hostile,
                "4441234567",
                "delivery",
                "sin grasa",
                "whatsapp",
                "USD",
                "efectivo",
                "staff-1",
            ],
        )

    def test_create_order_staff_reads_the_id_when_the_driver_gives_text(self):
        new_id = uuid.uuid4()
        gateway, _ = self.open_gateway(result=str(new_id))

        result = gateway.create_order_staff(
            items=[LINE],
            customer_name="Ana",
            customer_phone="",
            delivery_type="pickup",
            delivery_address={},
            notes="",
            channel="mostrador",
            currency="MXN",
            payment_method=None,
            staff_ref="staff-1",
        )

        self.assertEqual(result, new_id)

    def test_no_gateway_files_an_unpaid_guest_order(self):
        # Rule 1 at the Python layer (F2): create_order_web is gone from the real gateway and the
        # double; the only way a web order is born is the paid webhook.
        self.assertFalse(hasattr(PostgresGateway, "create_order_web"))
        self.assertFalse(hasattr(FakeGateway, "create_order_web"))

    def test_a_function_missing_in_the_database_is_told_apart_and_is_still_unavailable(self):
        error = ProgrammingError(
            "function public.checkout_attempt_result(p_attempt_id => uuid) does not exist"
        )
        error.__cause__ = MissingFunction(str(error))
        gateway, _ = self.open_gateway(error=error)
        with (
            self.assertLogs("ventas.services", level="ERROR"),
            self.assertRaises(GatewayFunctionMissing) as caught,
        ):
            gateway.checkout_attempt_result(uuid.uuid4())
        self.assertEqual(caught.exception.function, "public.checkout_attempt_result")
        self.assertIsInstance(caught.exception, GatewayUnavailable)

    def test_the_double_offers_what_the_real_gateway_offers(self):
        public = {
            name
            for name in dir(PostgresGateway)
            if not name.startswith("_") and callable(getattr(PostgresGateway, name))
        }

        self.assertTrue(public)
        self.assertTrue(public <= {name for name in dir(FakeGateway) if not name.startswith("_")})

    def test_get_gateway_gives_the_real_one(self):
        self.assertIsInstance(get_gateway(), PostgresGateway)


class OrderLotsGatewayTests(SimpleTestCase):
    def test_order_lots_reads_the_view_for_one_order_with_exact_weights(self):
        order_id = uuid.uuid4()
        rows = [
            {
                "line_no": 1,
                "lot_id": 41,
                "product_id": 7,
                "product_name": "Pollo entero",
                "pieces": 2,
                "piece_weight_kg": "1.500",
                "returned": False,
            }
        ]
        cursor = RecordingCursor(result=json.dumps(rows))
        gateway, patcher = gateway_over(cursor)
        self.addCleanup(patcher.stop)

        result = gateway.order_lots(order_id)

        ((sql, params),) = cursor.calls
        self.assertIn("FROM public.panel_order_lots", sql)
        self.assertEqual(params, [str(order_id)])
        self.assertEqual(result[0]["piece_weight_kg"], Decimal("1.500"))
        self.assertEqual(
            (result[0]["line_no"], result[0]["lot_id"], result[0]["pieces"]), (1, 41, 2)
        )
        self.assertIs(result[0]["returned"], False)


class CheckoutDoorsCallShapeTests(SimpleTestCase):
    """Each door of 20261128000001_pedido_nace_pagado.sql, called with its exact signature."""

    ATTEMPT = uuid.UUID("11111111-1111-1111-1111-111111111111")
    ORDER = uuid.UUID("22222222-2222-2222-2222-222222222222")

    def call(self, result, method, *args, **kwargs):
        cursor = RecordingCursor(result=result)
        gateway, patcher = gateway_over(cursor)
        self.addCleanup(patcher.stop)
        answer = getattr(gateway, method)(*args, **kwargs)
        ((sql, params),) = cursor.calls
        return answer, sql, params

    def test_open_checkout_attempt_sends_the_twelve_arguments_in_order(self):
        stored = {
            "attempt_id": str(self.ATTEMPT),
            "total_mxn": "300.00",
            "total_usd": None,
            "amount_minor": 30000,
            "currency": "mxn",
            "expires_at": "2026-11-28T12:00:00+00:00",
            "checkout_minutes": 30,
        }
        answer, sql, params = self.call(
            json.dumps(stored),
            "open_checkout_attempt",
            lines=[{"product_id": 1}],
            shipping_mxn=Decimal("0.00"),
            currency="MXN",
            fx_rate=None,
            customer_name="Ana",
            customer_phone="4441234567",
            user_id=None,
            delivery_type="pickup",
            delivery_address={},
            notes="",
            channel="web",
            provider="stripe",
        )

        self.assertIn("public.open_checkout_attempt(", sql)
        self.assertEqual(sql.count("%s"), 12)
        self.assertEqual(json.loads(params[0]), [{"product_id": 1}])
        self.assertEqual(
            params[1:],
            [
                Decimal("0.00"),
                "MXN",
                None,
                "Ana",
                "4441234567",
                None,
                "pickup",
                "{}",
                None,
                "web",
                "stripe",
            ],
        )
        self.assertEqual(answer["attempt_id"], self.ATTEMPT)
        self.assertEqual(answer["amount_minor"], 30000)

    def test_attach_checkout_attempt_session(self):
        _, sql, params = self.call(
            None, "attach_checkout_attempt_session", self.ATTEMPT, "cs_1", "x"
        )

        self.assertIn("public.attach_checkout_attempt_session(%s::uuid, %s, %s)", sql)
        self.assertEqual(params, [str(self.ATTEMPT), "cs_1", "x"])

    def test_abandon_checkout_attempt(self):
        answer, sql, params = self.call("abandoned", "abandon_checkout_attempt", self.ATTEMPT)

        self.assertIn("public.abandon_checkout_attempt(%s::uuid)", sql)
        self.assertEqual((params, answer), ([str(self.ATTEMPT)], "abandoned"))

    def test_complete_checkout_attempt_reads_outcome_order_and_second_batch(self):
        result = {
            "outcome": "paid",
            "order_id": str(self.ORDER),
            "public_ref": "7K3MQ9XA",
            "second_batch": True,
        }
        answer, sql, params = self.call(
            json.dumps(result),
            "complete_checkout_attempt",
            "evt_1",
            "cs_1",
            self.ATTEMPT,
            30000,
            "mxn",
            "pi_1",
        )

        self.assertIn("public.complete_checkout_attempt(%s, %s, %s::uuid, %s, %s, %s)", sql)
        self.assertEqual(params, ["evt_1", "cs_1", str(self.ATTEMPT), 30000, "mxn", "pi_1"])
        self.assertEqual(answer["outcome"], "paid")
        self.assertEqual(answer["order_id"], str(self.ORDER))
        self.assertIs(answer["second_batch"], True)

    def test_expire_checkout_attempt(self):
        answer, sql, params = self.call("expired", "expire_checkout_attempt", "evt_2", "cs_1")

        self.assertIn("public.expire_checkout_attempt(%s, %s)", sql)
        self.assertEqual((params, answer), (["evt_2", "cs_1"], "expired"))

    def test_checkout_attempt_result_is_read_through_its_door(self):
        result = {"status": "completed", "public_ref": "7K3MQ9XA", "second_batch": False}
        answer, sql, params = self.call(json.dumps(result), "checkout_attempt_result", self.ATTEMPT)

        self.assertIn("public.checkout_attempt_result(%s::uuid)", sql)
        self.assertEqual(params, [str(self.ATTEMPT)])
        self.assertEqual(answer, result)


class OnlyRulesBecomeGatewayErrorsTests(SimpleTestCase):
    """GGA: a database failure whose text merely contains a code word is not a rule of the store;
    only SQLSTATE P0001 (`RAISE EXCEPTION`) is."""

    def test_a_non_rule_error_that_mentions_a_code_is_unavailable(self):
        error = ProgrammingError('column "invalid_amount" does not exist')
        cursor = RecordingCursor(error=error)
        gateway, patcher = gateway_over(cursor)
        self.addCleanup(patcher.stop)

        with self.assertLogs("ventas.services", "ERROR"), self.assertRaises(GatewayUnavailable):
            gateway.quote_cart([LINE], "MXN")
