"""The automatic exchange rate: when it may be recorded and when the manual one rules.

The panel offers two modes. Automatic: a public source is read and the rate is recorded through
`record_fx_rate`. Manual: the admin sets the rate in Ajustes and that one rules over the
automatic one while it is fresh. The source sits behind a two-member interface (`name`,
`fetch()`), so these tests use a fake and never touch the network.
"""

from datetime import datetime, timedelta
from decimal import Decimal

from django.test import SimpleTestCase
from django.utils import timezone

from ventas import fx_refresh
from ventas.fx_refresh import FxObservation, FxSourceError, refresh_automatic_rate


class FakeSource:
    """A public source of the rate that answers what the test says, and counts its calls."""

    name = "fallback"

    def __init__(self, observation=None, error=None):
        self.observation = observation
        self.error = error
        self.calls = 0

    def fetch(self):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.observation


class RecordingGateway:
    """The two methods of the store the refresh talks to: what is in force and what it records."""

    def __init__(self, in_force):
        self.in_force = in_force
        self.recorded = []

    def current_fx(self):
        return self.in_force

    def record_fx_rate(self, rate, source, fetched_on):
        self.recorded.append((rate, source, fetched_on))
        return len(self.recorded)


def in_force(source, status="ok", rate="18.5000"):
    if source is None:
        return {"status": "missing", "rate": None, "source": None, "fetched_on": None}
    return {
        "status": status,
        "rate": Decimal(rate),
        "source": source,
        "fetched_on": timezone.localdate(),
    }


def observed(rate="17.9876", days_ago=0):
    return FxObservation(
        rate=Decimal(rate), observed_on=timezone.localdate() - timedelta(days=days_ago)
    )


class ManualRulesTests(SimpleTestCase):
    def test_a_fresh_manual_rate_wins_over_the_automatic_one(self):
        gateway = RecordingGateway(in_force("manual", status="ok"))
        source = FakeSource(observed())

        result = refresh_automatic_rate(gateway, source)

        self.assertEqual(result, fx_refresh.KEPT_MANUAL)
        self.assertEqual(gateway.recorded, [])
        self.assertEqual(source.calls, 0)

    def test_a_stale_manual_rate_gives_way_to_the_automatic_one(self):
        gateway = RecordingGateway(in_force("manual", status="stale"))
        source = FakeSource(observed())

        result = refresh_automatic_rate(gateway, source)

        self.assertEqual(result, fx_refresh.RECORDED)
        self.assertEqual(len(gateway.recorded), 1)

    def test_without_any_rate_the_automatic_one_is_recorded(self):
        gateway = RecordingGateway(in_force(None))

        result = refresh_automatic_rate(gateway, FakeSource(observed()))

        self.assertEqual(result, fx_refresh.RECORDED)

    def test_an_automatic_rate_in_force_is_replaced_by_a_newer_automatic_one(self):
        gateway = RecordingGateway(in_force("fallback", status="ok"))

        result = refresh_automatic_rate(gateway, FakeSource(observed()))

        self.assertEqual(result, fx_refresh.RECORDED)


class RecordingTests(SimpleTestCase):
    def test_the_rate_is_recorded_as_a_decimal_with_its_source_and_date(self):
        gateway = RecordingGateway(in_force(None))
        day = timezone.localdate() - timedelta(days=1)

        refresh_automatic_rate(gateway, FakeSource(FxObservation(Decimal("17.98765"), day)))

        [(rate, source, fetched_on)] = gateway.recorded
        self.assertIsInstance(rate, Decimal)
        self.assertEqual(rate, Decimal("17.9877"))  # numeric(12,4), half up
        self.assertEqual((source, fetched_on), ("fallback", day))

    def test_a_source_that_fails_records_nothing_and_says_so(self):
        gateway = RecordingGateway(in_force(None))
        source = FakeSource(error=FxSourceError("no answer"))

        result = refresh_automatic_rate(gateway, source)

        self.assertEqual(result, fx_refresh.UNAVAILABLE)
        self.assertEqual(gateway.recorded, [])

    def test_an_unusable_rate_is_never_recorded(self):
        today = timezone.localdate()
        for rate in ("0", "-1", "NaN", "Infinity", "1000.5", "0.00001", "1e30", "1e-30", "-1e30"):
            with self.subTest(rate=rate):
                gateway = RecordingGateway(in_force(None))

                result = refresh_automatic_rate(
                    gateway, FakeSource(FxObservation(Decimal(rate), today))
                )

                self.assertEqual(result, fx_refresh.UNAVAILABLE)
                self.assertEqual(gateway.recorded, [])

    def test_a_rate_from_the_future_is_never_recorded(self):
        gateway = RecordingGateway(in_force(None))
        tomorrow = timezone.localdate() + timedelta(days=1)

        result = refresh_automatic_rate(gateway, FakeSource(FxObservation(Decimal("18"), tomorrow)))

        self.assertEqual(result, fx_refresh.UNAVAILABLE)
        self.assertEqual(gateway.recorded, [])

    def test_a_float_rate_is_refused_because_money_is_decimal(self):
        gateway = RecordingGateway(in_force(None))

        result = refresh_automatic_rate(
            gateway, FakeSource(FxObservation(17.98, timezone.localdate()))
        )

        self.assertEqual(result, fx_refresh.UNAVAILABLE)
        self.assertEqual(gateway.recorded, [])

    def test_an_observation_day_that_is_not_a_plain_date_is_refused_without_raising(self):
        gateway = RecordingGateway(in_force(None))
        for day in (timezone.now(), datetime(2026, 1, 1), "2026-11-27", None):
            with self.subTest(day=day):
                result = refresh_automatic_rate(
                    gateway, FakeSource(FxObservation(Decimal("18"), day))
                )

                self.assertEqual(result, fx_refresh.UNAVAILABLE)
                self.assertEqual(gateway.recorded, [])

    def test_the_source_name_must_be_one_the_store_knows(self):
        gateway = RecordingGateway(in_force(None))
        source = FakeSource(observed())
        source.name = "somewhere"

        with self.assertRaises(ValueError):
            refresh_automatic_rate(gateway, source)

        self.assertEqual(gateway.recorded, [])
