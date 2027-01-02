"""The delivery window: when the store promised an order, and which orders are late.

The admin sets its hours in Ajustes («Tiempo para entregar») and they run only while the store is
open: with four hours and a store that closes at 17:00, what is paid at 16:00 is promised for 11:00
of the next open day, never for 20:00. The home, the board, the deliveries, the Asistente, the
Agenda, Productividad and the bell all read it here, so they count the same orders.
"""

import datetime
from dataclasses import dataclass
from functools import cached_property

from django.db.models import Count, Q
from django.utils import timezone

from ventas import domain, negocio
from ventas.models import PanelOrder, ShopSettings

NOTHING = datetime.timedelta(0)
# How far a window is followed. A store that has not opened enough by then has a broken schedule.
REACH_DAYS = 90


@dataclass(frozen=True)
class DeliveryWindow:
    hours: int
    schedule: negocio.Schedule
    now: datetime.datetime

    @classmethod
    def current(cls):
        """The window in force, seen from now. One for the whole page: it reads the database."""
        hours = ShopSettings.current().delivery_window_hours or 4
        return cls(hours, negocio.schedule(), timezone.now())

    @property
    def minutes(self):
        return self.hours * 60

    def _open(self, moment, step):
        """When the store opens and closes, from the day of `moment` onwards (1) or back (-1)."""
        first = timezone.localdate(moment)
        for ahead in range(REACH_DAYS):
            day = first + datetime.timedelta(days=ahead * step)
            if str(day.isoweekday()) in self.schedule.days:
                yield tuple(
                    timezone.make_aware(datetime.datetime.combine(day, hour))
                    for hour in (self.schedule.opens, self.schedule.closes)
                )

    @property
    def is_open(self):
        """Whether the store is open at this moment."""
        opens, closes = next(self._open(self.now, 1), (self.now, self.now))
        return opens <= self.now < closes

    def promised_at(self, paid_at):
        """When the store promised an order: the hours of the window after it was paid."""
        left = datetime.timedelta(hours=self.hours)
        for opens, closes in self._open(paid_at, 1):
            start = max(opens, paid_at)
            if left <= closes - start:
                return start + left
            left -= max(closes - start, NOTHING)
        return paid_at + datetime.timedelta(hours=self.hours)

    @cached_property
    def late_since(self):
        """An order paid before this moment and not delivered is late: its hours are over."""
        left = datetime.timedelta(hours=self.hours)
        for opens, closes in self._open(self.now, -1):
            end = min(closes, self.now)
            if left <= end - opens:
                return end - left
            left -= max(end - opens, NOTHING)
        return self.now - datetime.timedelta(hours=self.hours)

    def is_late(self, order):
        return order.status in domain.OPEN_STATUSES and order.created_at < self.late_since

    def count(self):
        """How many paid orders have not reached the customer, and how many of them are late."""
        found = PanelOrder.objects.filter(status__in=domain.OPEN_STATUSES).aggregate(
            open=Count("pk"), late=Count("pk", filter=Q(created_at__lt=self.late_since))
        )
        return found["open"], found["late"]
