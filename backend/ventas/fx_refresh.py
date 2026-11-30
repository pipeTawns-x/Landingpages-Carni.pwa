"""The automatic exchange rate: read a public source and record it, unless the manual rate rules.

Two modes, both set from Ajustes in the panel:

* Automatic: a source (anything with a `name` and a `fetch()`) gives today's rate and it is
  recorded through the store function `record_fx_rate`.
* Manual: the admin sets the rate and that one rules over the automatic one for as long as it is
  fresh (the store's `current_fx` reading, `PostgresGateway.current_fx`, calls a rate stale after
  four days). Once it is stale the automatic rate takes over again, so a forgotten manual rate
  never switches dollars off.

The money is `Decimal` all the way: a source must hand a `Decimal`, never a float.
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.utils import timezone

RECORDED = "recorded"
KEPT_MANUAL = "kept_manual"
UNAVAILABLE = "unavailable"

# What `fx_rates.source` accepts besides "manual", which only the admin writes.
AUTOMATIC_SOURCES = ("banxico", "fallback")

MAX_RATE = Decimal("1000")
RATE_STEP = Decimal("0.0001")  # fx_rates.rate is numeric(12,4)


class FxSourceError(Exception):
    """The public source did not answer, or answered something that is not a rate."""


@dataclass(frozen=True)
class FxObservation:
    """A rate in pesos per dollar and the day the source observed it."""

    rate: Decimal
    observed_on: date


def _usable(observation):
    """The rate, rounded the way the table keeps it, or None when it cannot be recorded."""
    rate = observation.rate
    if not isinstance(rate, Decimal) or not rate.is_finite():
        return None
    # Bounds first: quantizing 1e30 to four decimals overflows the context precision and raises.
    if rate <= 0 or rate > MAX_RATE:
        return None
    try:
        rate = rate.quantize(RATE_STEP, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None
    if rate <= 0:  # 0.00001 rounds to nothing
        return None
    # A datetime is a date for Python, but comparing it with one raises: only a plain date counts.
    if type(observation.observed_on) is not date:
        return None
    if observation.observed_on > timezone.localdate():
        return None
    return rate


def refresh_automatic_rate(gateway, source):
    """Record the rate of `source` unless a fresh manual rate is in force.

    Returns `KEPT_MANUAL` (the source was not even asked), `RECORDED`, or `UNAVAILABLE` (the
    source failed or gave something unusable: nothing is recorded and the rate in force stays).
    """
    if source.name not in AUTOMATIC_SOURCES:
        raise ValueError(f"unknown automatic source: {source.name!r}")
    current = gateway.current_fx()
    if current["source"] == "manual" and current["status"] == "ok":
        return KEPT_MANUAL
    try:
        observation = source.fetch()
    except FxSourceError:
        return UNAVAILABLE
    rate = _usable(observation)
    if rate is None:
        return UNAVAILABLE
    gateway.record_fx_rate(rate, source.name, observation.observed_on)
    return RECORDED
