"""Tests of the two gateway methods behind the settings page: the current rate and the manual one.

Like the rest of the real gateway, they run Postgres functions SQLite does not have, so what is
proved here is how they talk: which statement, which parameters and how the answer is read.
"""

from datetime import UTC, date, datetime
from decimal import Decimal

from django.db import InternalError
from django.test import SimpleTestCase

from ventas import services
from ventas.services import GatewayError, PostgresGateway
from ventas.tests.support import RecordingCursor, gateway_over


class RaisedByTheStore(Exception):
    sqlstate = "P0001"


class CurrentFxTests(SimpleTestCase):
    def open_gateway(self, **cursor_args):
        cursor = RecordingCursor(**cursor_args)
        gateway, patcher = gateway_over(cursor)
        self.addCleanup(patcher.stop)
        return gateway, cursor

    def test_it_reads_the_view_current_fx_and_turns_the_text_into_numbers(self):
        answer = {
            "status": "ok",
            "rate": "18.5000",
            "buffer_pct": "2.00",
            "house_rate": "18.1300",
            "fetched_on": "2026-11-16",
            "source": "manual",
            "updated_at": "2026-11-16T17:42:10.250000+00:00",
        }
        gateway, cursor = self.open_gateway(result=answer)

        fx = gateway.current_fx()

        self.assertIn("public.current_fx", cursor.calls[0][0])
        self.assertEqual(
            fx,
            {
                "status": "ok",
                "rate": Decimal("18.5000"),
                "buffer_pct": Decimal("2.00"),
                "house_rate": Decimal("18.1300"),
                "fetched_on": date(2026, 11, 16),
                "source": "manual",
                "updated_at": datetime(2026, 11, 16, 17, 42, 10, 250000, tzinfo=UTC),
            },
        )

    def test_the_update_time_is_the_one_of_the_row_the_view_shows(self):
        gateway, cursor = self.open_gateway(result={"status": "missing"})

        gateway.current_fx()

        sql = cursor.calls[0][0]
        # The row is found by the key of the table (day and source), never by its own ordering.
        self.assertIn("public.fx_rates", sql)
        self.assertIn("r.fetched_on = f.fetched_on AND r.source = f.source", sql)
        self.assertIn("created_at", sql)

    def test_without_any_rate_the_view_says_missing_and_the_numbers_are_none(self):
        gateway, _ = self.open_gateway(result={"status": "missing"})

        fx = gateway.current_fx()

        self.assertEqual(fx["status"], "missing")
        self.assertIsNone(fx["rate"])
        self.assertIsNone(fx["buffer_pct"])
        self.assertIsNone(fx["fetched_on"])
        self.assertIsNone(fx["updated_at"])


class SetManualFxRateTests(SimpleTestCase):
    def open_gateway(self, **cursor_args):
        cursor = RecordingCursor(**cursor_args)
        gateway, patcher = gateway_over(cursor)
        self.addCleanup(patcher.stop)
        return gateway, cursor

    def test_it_calls_the_function_with_every_value_as_a_parameter(self):
        gateway, cursor = self.open_gateway(result=7)

        row_id = gateway.set_manual_fx_rate(Decimal("18.5"), staff_ref="user-1")

        sql, params = cursor.calls[0]
        self.assertIn("public.set_manual_fx_rate(%s, %s, %s)", sql)
        self.assertEqual(params, [Decimal("18.5"), None, "user-1"])
        self.assertEqual(row_id, 7)

    def test_the_buffer_is_sent_when_given(self):
        gateway, cursor = self.open_gateway(result=7)

        gateway.set_manual_fx_rate(Decimal("18.5"), buffer_pct=Decimal("3"))

        self.assertEqual(cursor.calls[0][1], [Decimal("18.5"), Decimal("3"), None])

    def test_a_refusal_of_the_function_is_a_rule_of_the_store(self):
        error = InternalError("invalid_rate: the rate must be between 0 and 1000")
        error.__cause__ = RaisedByTheStore()
        gateway, _ = self.open_gateway(error=error)

        with self.assertRaises(GatewayError) as caught:
            gateway.set_manual_fx_rate(Decimal("0"))

        self.assertEqual(caught.exception.code, "invalid_rate")

    def test_it_is_a_method_of_the_real_gateway(self):
        self.assertTrue(callable(PostgresGateway.set_manual_fx_rate))
        self.assertTrue(callable(PostgresGateway.current_fx))


class RecordFxRateTests(SimpleTestCase):
    def open_gateway(self, **cursor_args):
        cursor = RecordingCursor(**cursor_args)
        gateway, patcher = gateway_over(cursor)
        self.addCleanup(patcher.stop)
        return gateway, cursor

    def test_it_calls_the_function_with_every_value_as_a_parameter(self):
        gateway, cursor = self.open_gateway(result=9)

        row_id = gateway.record_fx_rate(Decimal("17.9877"), "fallback", date(2026, 11, 27))

        sql, params = cursor.calls[0]
        self.assertIn("public.record_fx_rate(%s, %s, %s)", sql)
        self.assertEqual(params, [Decimal("17.9877"), "fallback", date(2026, 11, 27)])
        self.assertEqual(row_id, 9)

    def test_a_refusal_of_the_function_is_a_rule_of_the_store(self):
        error = InternalError("invalid_rate: the date must be today or earlier")
        error.__cause__ = RaisedByTheStore()
        gateway, _ = self.open_gateway(error=error)

        with self.assertRaises(GatewayError) as caught:
            gateway.record_fx_rate(Decimal("18"), "fallback", date(2999, 1, 1))

        self.assertEqual(caught.exception.code, "invalid_rate")


class RateErrorCodeTests(SimpleTestCase):
    def test_invalid_rate_is_one_of_the_codes_the_store_raises(self):
        # set_manual_fx_rate and record_fx_rate raise it (20261113000003).
        self.assertIn("invalid_rate", services.ERROR_CODES)
