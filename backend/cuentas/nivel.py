"""The level of a customer: what they bought this week, Monday to Sunday in the hour of the store.

It is the one place in Django that says what counts. The database keeps the same rule for the
online orders it awards (`_loyalty_week_spend`), which cannot see the counter sales of an account.
"""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import Q, Sum
from django.utils import timezone

from ventas.models import LoyaltyTier, OrderAccount, OrderPayment, PanelOrder, PhonePoints

ZERO = Decimal("0.00")


def semana(at=None):
    """The first instant of the week of `at` (now by default) and of the next one."""
    day = timezone.localtime(at).date()
    monday = day - timedelta(days=day.weekday())
    start, end = (
        timezone.make_aware(datetime.combine(first, time.min))
        for first in (monday, monday + timedelta(days=7))
    )
    return start, end


def devueltas():
    """The orders whose money went back whole."""
    return OrderPayment.objects.filter(status=OrderPayment.Status.REFUNDED).values("order_id")


def _de_mostrador(account, phone, start, end):
    """The counter sales of `account` (and of `phone` nobody owns yet) that count in the week."""
    theirs = Q()
    if account is not None:
        theirs |= Q(account_id=account)
    if phone is not None:
        theirs |= Q(phone=phone)
    if not theirs:
        return PhonePoints.objects.none()
    return (
        PhonePoints.objects.filter(theirs, created_at__gte=start, created_at__lt=end)
        .exclude(status__in=(PhonePoints.Status.WAITING, PhonePoints.Status.VOID))
        .exclude(order_id__in=devueltas())
        .exclude(order_id__in=PanelOrder.objects.filter(status="cancelled").values("order_id"))
    )


def _suma(rows, field):
    return rows.aggregate(total=Sum(field))["total"] or ZERO


def mostrador_en_la_semana(account, phone=None, at=None) -> Decimal:
    """What they bought at the counter that week: the part the database does not see."""
    return _suma(_de_mostrador(account, phone, *semana(at)), "order_total")


def gastado_en_la_semana(account, phone=None, at=None) -> Decimal:
    """What `account` (and the sales of `phone` nobody owns yet) bought in that week.

    A counter sale counts once it is paid, which is when it has points; an online order, once it is
    delivered. Neither counts if it was cancelled or given back.
    """
    start, end = semana(at)
    counter = _de_mostrador(account, phone, start, end)
    spend = _suma(counter, "order_total")
    if account is None:
        return spend
    online = (
        PanelOrder.objects.filter(
            pk__in=OrderAccount.objects.filter(account_id=account).values("order_id"),
            status="delivered",
            created_at__gte=start,
            created_at__lt=end,
        )
        .exclude(pk__in=devueltas())
        .exclude(pk__in=counter.values("order_id"))
    )
    return spend + _suma(online, "total_mxn")


def niveles():
    """The levels, from the lowest to the highest."""
    return list(LoyaltyTier.objects.order_by("min_spend_mxn"))


def nivel_de(spend, levels):
    """The level `spend` reaches and the one after it; either may be None."""
    reached = [level for level in levels if level.min_spend_mxn <= spend]
    ahead = [level for level in levels if level.min_spend_mxn > spend]
    return (reached[-1] if reached else None), (ahead[0] if ahead else None)
