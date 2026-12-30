"""The cash close («corte de caja»): what the store charged since the last one, counted.

The rule is that every sale charged in the store enters exactly one close, and what keeps it is a
row of `CashMovement` per sale: a sale is still to be closed while it has none. Nothing is dated
or guessed, so a sale charged while the owner counts, or paid after she closed, waits for the next
one. A closed sale that is cancelled later enters the next close as money returned, because the
first one is not rewritten. What a sale is worth never comes from the page: the page says which
ones it showed, and each one is read here again.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import (
    Avg,
    Case,
    Count,
    DecimalField,
    Exists,
    F,
    OuterRef,
    Q,
    RowRange,
    Subquery,
    Sum,
    TextField,
    Value,
    When,
    Window,
)
from django.db.models.functions import Coalesce, ExtractIsoWeekDay
from django.utils import timezone

from cuentas.models import Trabajador
from ventas.domain import PAYMENT_LABELS, SALE_STATUSES, STAFF_CHANNELS
from ventas.models import (
    CashClose,
    CashCount,
    CashMethod,
    CashMovement,
    OrderAssignment,
    PanelOrder,
)

ZERO = Decimal("0")
# The ones that are always on the page, with sales or without.
USUAL = (CashMethod.CASH, CashMethod.CARD, CashMethod.TRANSFER)
# How many closes of the same day of the week make the usual one: about a month.
SAME_DAYS = 4
COLUMNS = ("order_id", "kind", "method", "total_mxn", "total_usd", "staff_ref", "created_at")


class CloseChangedError(Exception):
    """What the page showed is no longer what there is to close."""


@dataclass(frozen=True)
class Movement:
    """One sale still to be closed, or the money returned of one that already was (negative)."""

    order_id: UUID
    kind: str
    method: str
    amount: Decimal
    amount_mxn: Decimal
    staff_ref: str
    sold_at: datetime


@dataclass(frozen=True)
class MethodTotal:
    method: str
    sales: int
    returns: int
    amount: Decimal

    @property
    def label(self) -> str:
        return CashMethod(self.method).label


@dataclass(frozen=True)
class Share:
    """Someone, or a way of paying, with its place and its part of what was sold."""

    place: int
    name: str
    sales: int
    amount: Decimal
    percent: int


@dataclass(frozen=True)
class Online:
    """What was paid on the web: it is already in the bank, so nobody counts it."""

    sales: int
    amount: Decimal


@dataclass(frozen=True)
class OpenClose:
    """What there is to close right now."""

    number: int
    since: datetime
    opening_cash: Decimal
    movements: list[Movement]
    online: Online

    @property
    def methods(self) -> list[MethodTotal]:
        """The usual ways of paying, and the others only when something was paid that way."""
        return totals_by_method(self.movements)

    @property
    def seen(self) -> str:
        """The sales the page shows, for the form to send them back: «order:kind order:kind»."""
        return " ".join(f"{one.order_id}:{one.kind}" for one in self.movements)

    @property
    def total(self) -> Decimal:
        return sum((one.amount_mxn for one in self.movements), ZERO)


def totals_by_method(movements) -> list[MethodTotal]:
    groups = defaultdict(list)
    for one in movements:
        groups[one.method].append(one)
    return [
        _total(method, groups[method]) for method in CashMethod if method in USUAL or groups[method]
    ]


def _total(method, movements) -> MethodTotal:
    returns = sum(one.kind == CashMovement.Kind.RETURN for one in movements)
    amount = sum((one.amount for one in movements), ZERO)
    return MethodTotal(method.value, len(movements) - returns, returns, amount)


def by_way(movements) -> list[Share]:
    """How much came in by each way of paying, in pesos."""
    return _shares(movements, lambda one: CashMethod(one.method).label)


def by_person(movements) -> list[Share]:
    """How much each person charged, by the name the team has in Ajustes or the one they prepared
    an order with. Whoever has neither is the administration."""
    accounts = {one.staff_ref for one in movements}
    names = dict(
        OrderAssignment.objects.filter(staff_ref__in=accounts)
        .exclude(staff_name="")
        .order_by("started_at")
        .values_list("staff_ref", "staff_name")
    )
    for account, name in Trabajador.objects.values_list("account_id", "name"):
        if str(account) in accounts:
            names[str(account)] = name
    return _shares(movements, lambda one: names.get(one.staff_ref, "Administración"))


def _shares(movements, name_of) -> list[Share]:
    """The movements grouped by a name, the biggest first. A tie shares its place, like RANK."""
    groups = defaultdict(list)
    for one in movements:
        groups[name_of(one)].append(one)
    amounts = {name: sum(one.amount_mxn for one in group) for name, group in groups.items()}
    total = sum(amounts.values())
    return [
        Share(
            place=1 + sum(other > amount for other in amounts.values()),
            name=name,
            sales=sum(one.kind == CashMovement.Kind.SALE for one in groups[name]),
            amount=amount,
            percent=max(round(amount * 100 / total), 0) if total > 0 else 0,
        )
        for name, amount in sorted(amounts.items(), key=lambda pair: (-pair[1], pair[0]))
    ]


def paid_online(since, until) -> Online:
    paid = PanelOrder.objects.filter(
        channel="web", status__in=SALE_STATUSES, created_at__gte=since, created_at__lte=until
    ).aggregate(sales=Count("pk"), amount=Sum("total_mxn"))
    return Online(paid["sales"], paid["amount"] or ZERO)


def _beginning(now) -> datetime:
    """Where the sales start to count: the opening of the very first close, or today."""
    first = CashClose.objects.order_by("number").first()
    if first is not None:
        return first.since
    return timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)


def _still_to_close(now):
    """What enters the next close, the oldest first: the sales charged in the store that are in
    none yet, and the ones of an earlier close that were cancelled later, each only once."""
    closed = CashMovement.objects.filter(order_id=OuterRef("pk"))
    in_the_store = PanelOrder.objects.filter(
        channel__in=STAFF_CHANNELS, created_at__gte=_beginning(now)
    ).annotate(
        method=Case(
            When(
                payment_method=CashMethod.CASH,
                currency="USD",
                then=Value(CashMethod.DOLLARS.value),
            ),
            When(payment_method__in=list(PAYMENT_LABELS), then=F("payment_method")),
            default=Value(CashMethod.UNKNOWN.value),
            output_field=TextField(),
        )
    )
    sale, returned = CashMovement.Kind.SALE, CashMovement.Kind.RETURN
    sold = in_the_store.filter(~Exists(closed), status__in=SALE_STATUSES)
    given_back = in_the_store.filter(
        Exists(closed), ~Exists(closed.filter(kind=returned)), status="cancelled"
    )
    sides = _side(sold, sale).union(_side(given_back, returned), all=True)
    return sides.order_by("created_at", "order_id")


def _side(orders, kind):
    # A side of a UNION carries no order of its own.
    said = orders.order_by().annotate(kind=Value(kind.value, output_field=TextField()))
    return said.values(*COLUMNS)


def _movement(row) -> Movement:
    in_dollars = row["method"] == CashMethod.DOLLARS
    sign = -1 if row["kind"] == CashMovement.Kind.RETURN else 1
    return Movement(
        order_id=row["order_id"],
        kind=row["kind"],
        method=row["method"],
        amount=sign * ((row["total_usd"] or ZERO) if in_dollars else row["total_mxn"]),
        amount_mxn=sign * row["total_mxn"],
        staff_ref=row["staff_ref"] or "",
        sold_at=row["created_at"],
    )


def last_close() -> CashClose | None:
    return CashClose.objects.order_by("-number").first()


def open_close(now=None) -> OpenClose:
    now = now or timezone.now()
    last = last_close()
    since = last.until if last else _beginning(now)
    return OpenClose(
        number=last.number + 1 if last else 1,
        since=since,
        # The change she opens with is the same one day after another.
        opening_cash=last.opening_cash if last else ZERO,
        movements=[_movement(row) for row in _still_to_close(now)],
        online=paid_online(since, now),
    )


def close(
    *,
    number,
    seen,
    counted,
    by="",
    by_name="",
    opening_cash=ZERO,
    cash_out=ZERO,
    cash_out_reason="",
    note="",
    now=None,
) -> CashClose:
    """Keep the close `number` with the sales the page showed (`seen`) and what was counted.

    `seen` are pairs of order and kind, and `counted` goes by method. Raises `CloseChangedError`
    when that close was already made, or when a sale she saw is no longer there.
    """
    now = now or timezone.now()
    opened = open_close(now)
    seen = set(seen)
    movements = [one for one in opened.movements if (one.order_id, one.kind) in seen]
    if number != opened.number or len(movements) != len(seen):
        raise CloseChangedError
    try:
        with transaction.atomic():
            done = CashClose.objects.create(
                number=opened.number,
                since=opened.since,
                until=now,
                closed_by=by,
                closed_by_name=by_name,
                opening_cash=opening_cash,
                cash_out=cash_out,
                cash_out_reason=cash_out_reason,
                note=note,
                online_sales=opened.online.sales,
                online_amount=opened.online.amount,
            )
            CashMovement.objects.bulk_create(
                CashMovement(close=done, **vars(one)) for one in movements
            )
            CashCount.objects.bulk_create(_counts(done, movements, counted))
    except IntegrityError as error:
        raise CloseChangedError from error
    return done


def _counts(done, movements, counted):
    """One line per way of paying that had sales or was counted. The drawer adds its change."""
    in_the_drawer = {CashMethod.CASH: done.opening_cash - done.cash_out}
    totals = {one.method: one for one in totals_by_method(movements)}
    for method in CashMethod:
        total = totals.get(method) or MethodTotal(method.value, 0, 0, ZERO)
        if method in totals or counted.get(method) is not None:
            yield CashCount(
                close=done,
                method=method,
                sales=total.sales,
                expected=total.amount + in_the_drawer.get(method, ZERO),
                counted=counted.get(method),
            )


def history(limit=None):
    """The closes, the newest first, each with what it sold (`sold`) and what the four before it on
    the same day of the week sold on average (`usual`, None for the first one of its day)."""
    closes = _with_what_they_sold().annotate(
        usual=Window(
            Avg("sold"), partition_by=["weekday"], order_by="number", frame=RowRange(-SAME_DAYS, -1)
        )
    )
    rows = list(closes.prefetch_related("counts").order_by("-number")[:limit])
    for one in rows:
        one.compared = compared(one.sold, one.usual)
    return rows


def sold_by(method) -> str:
    """The name of what a close sold by that way of paying, in `by_way_of_paying`."""
    return f"sold_{method or 'unknown'}"


def by_way_of_paying():
    """Every close, the oldest first, with what it sold in all (`sold`, in pesos) and by each way of
    paying (`sold_by`, dollars in dollars)."""
    ways = {
        sold_by(method): Sum("movements__amount", filter=Q(movements__method=method), default=ZERO)
        for method in CashMethod
    }
    return _with_what_they_sold().annotate(**ways).prefetch_related("counts").order_by("number")


def usual_of(moment, before=None) -> Decimal | None:
    """What a day of the week like that one sells: the average of its last four closes, or of the
    four earlier than the number `before`."""
    alike = _with_what_they_sold().filter(weekday=timezone.localtime(moment).isoweekday())
    if before is not None:
        alike = alike.filter(number__lt=before)
    sold = [one.sold for one in alike.order_by("-number")[:SAME_DAYS]]
    return sum(sold) / len(sold) if sold else None


def compared(sold, usual) -> int | None:
    """How many per cent more, or fewer when negative, than the usual."""
    return round((sold - usual) * 100 / usual) if usual else None


def _with_what_they_sold():
    sold = (
        CashMovement.objects.filter(close=OuterRef("pk"))
        .order_by()
        .values("close")
        .annotate(total=Sum("amount_mxn"))
        .values("total")
    )
    return CashClose.objects.annotate(
        sold=Coalesce(Subquery(sold), Value(ZERO), output_field=DecimalField()),
        weekday=ExtractIsoWeekDay("until"),
    )


def with_their_orders(movements):
    """Each movement with its order, for a page that lists them. An order may be gone: None."""
    orders = PanelOrder.objects.only("order_id", "daily_number", "customer_name").in_bulk(
        [one.order_id for one in movements]
    )
    return [(one, orders.get(one.order_id)) for one in movements]
