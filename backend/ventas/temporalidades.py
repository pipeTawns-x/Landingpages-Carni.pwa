"""The timeframes of the sales board: what one bar adds up and how far back the board goes.

Like the chart of a trading site, the board is read by the hour, the day, the week, the month, the
half-year or the year (Eduardo, 2026-12-22), and it walks back in time one window at a time:

    hora      the hours of one day, against the day before up to the same hour
    dia       7 days, against the 7 before
    semana    8 weeks of seven whole days counted back from the last one, against the 8 before
    mes       12 months of the calendar, against the same months a year before
    semestre  6 halves of the calendar; the change is the last one against the one before
    anio      5 years; the change is the last one against the one before

In halves and years the change is told of the last bar: few shops have ten years of sales to
compare five with five. A bar that is still running is compared up to the same date of the one
before it, so a year that has just begun does not look like a fall.
"""

import bisect
import calendar
import datetime
from dataclasses import dataclass

from django.utils import timezone

from panel.metrics import _start_of_local_day as start_of

DAY = datetime.timedelta(days=1)
HOUR = datetime.timedelta(hours=1)

LABELS = {
    "hora": "Hora",
    "dia": "Día",
    "semana": "Semana",
    "mes": "Mes",
    "semestre": "6 meses",
    "anio": "Año",
}
FRAMES = tuple(LABELS)
DEFAULT = "dia"
# (how many bars, how many days each) and (how many bars, how many months of the calendar each).
IN_DAYS = {"dia": (7, 1), "semana": (8, 7)}
IN_MONTHS = {"mes": (12, 1), "semestre": (6, 6), "anio": (5, 12)}
YEAR = 12


@dataclass(frozen=True)
class Window:
    """What the board covers. Every moment is aware; every day is a local one of the store."""

    frame: str
    # The first instant of each bar, the oldest first.
    starts: tuple[datetime.datetime, ...]
    # The first instant that is not in the window.
    closes: datetime.datetime
    # What the change is measured against: its first instant, and the first one that is out.
    before: tuple[datetime.datetime, datetime.datetime]
    # Whether its last bar holds today.
    running: bool = True
    # Whether the change is the one of the last bar and not the one of the whole window.
    of_last_bar: bool = False

    @property
    def opens(self):
        return self.starts[0]

    @property
    def first_day(self):
        return timezone.localtime(self.opens).date()

    @property
    def last_day(self):
        return timezone.localtime(self.closes).date() - DAY

    def bar_of(self, moment):
        """Which bar a moment of the window falls in."""
        return bisect.bisect_right(self.starts, moment) - 1

    @property
    def earlier(self):
        """The day that brings the window right before this one."""
        return self.first_day - DAY

    def later(self, today):
        """The day that brings the window right after this one; None when this one holds today."""
        if self.last_day >= today:
            return None
        return min(self.last_day + (self.last_day - self.first_day + DAY), today)


def _first_of_month(day, months=0):
    """The first day of the month that is `months` away from the one of `day`."""
    place = day.year * YEAR + day.month - 1 + months
    return datetime.date(place // YEAR, place % YEAR + 1, 1)


def _months_before(day, months):
    """The same date `months` before, or the last day of that month when it is shorter."""
    first = _first_of_month(day, -months)
    return first.replace(day=min(day.day, calendar.monthrange(first.year, first.month)[1]))


def of_days(until, bars, step=1, frame=DEFAULT, running=True):
    """`bars` bars of `step` days each, the last of which ends on the day `until`."""
    first = until - (bars * step - 1) * DAY
    return Window(
        frame=frame,
        starts=tuple(start_of(first + bar * step * DAY) for bar in range(bars)),
        closes=start_of(until + DAY),
        before=(start_of(first - bars * step * DAY), start_of(first)),
        running=running,
    )


def _of_hours(day, now, running):
    opens = start_of(day)
    yesterday = day - DAY
    same_hour = timezone.make_aware(
        datetime.datetime.combine(yesterday, timezone.localtime(now).time())
    )
    return Window(
        frame="hora",
        starts=tuple(opens + hour * HOUR for hour in range(24)),
        closes=start_of(day + DAY),
        before=(start_of(yesterday), same_hour if running else opens),
        running=running,
    )


def _of_months(frame, until, today):
    bars, months = IN_MONTHS[frame]
    # The bar that holds `until`: its month, its half or its year.
    last = datetime.date(until.year, (until.month - 1) // months * months + 1, 1)
    end = _first_of_month(last, months)
    running = today < end
    firsts = [_first_of_month(last, (bar - bars + 1) * months) for bar in range(bars)]
    if frame == "mes":
        since, over, back = _first_of_month(firsts[0], -YEAR), firsts[0], YEAR
    else:
        since, over, back = firsts[-2], last, months
    return Window(
        frame=frame,
        starts=tuple(start_of(first) for first in firsts),
        closes=start_of(today + DAY if running else end),
        before=(
            start_of(since),
            start_of(_months_before(today, back) + DAY if running else over),
        ),
        running=running,
        of_last_bar=frame != "mes",
    )


def window(frame, until=None):
    """The board of a timeframe that ends on the day `until`: today, when it is None or to come.

    A month, a half or a year that is over comes whole, whichever of its days was asked for.
    """
    now = timezone.now()
    today = timezone.localdate()
    until = min(until or today, today)
    if frame == "hora":
        return _of_hours(until, now, running=until == today)
    if frame in IN_MONTHS:
        return _of_months(frame, until, today)
    bars, step = IN_DAYS[frame]
    return of_days(until, bars, step, frame, running=until == today)
