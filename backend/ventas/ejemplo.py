"""The invented money of the example store: how its sales were paid, to whom, and its closes.

`preview_seed` draws the sales and this says how each one was paid, always the same way for the
same order, so running it again changes nothing. Only the throwaway SQLite of the preview, which
stands in for the database that writes the orders in production, goes through here.
"""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db import connection
from django.utils import timezone

from ventas import corte
from ventas.models import CashClose, CashMethod

CASHIERS = ("preview-colab-ana", "preview-colab-luis", "preview-colab-marta")
# Up to which number of a hundred a sale is paid in each way.
WAYS = {
    "mostrador": ((58, "efectivo"), (89, "tarjeta"), (100, "transferencia")),
    "whatsapp": ((76, "transferencia"), (100, "efectivo")),
}

CLOSES_DAYS = 42
CLOSES_AT = time(20)
CHANGE = Decimal("500")
# What the drawer was off by, one day after another. Most days it matches.
SLIPS = [Decimal(slip) for slip in ("0", "0", "-50", "0", "20", "0", "0", "-5.50", "0", "0", "0")]


def _paid(order_id, channel):
    way, cashier = int(order_id[-4:], 16) % 100, int(order_id[:4], 16) % 5
    method = next(name for top, name in WAYS[channel] if way < top)
    return method, CASHIERS[max(cashier - 2, 0)]


def sembrar_cobros():
    """Say how the invented sales were paid. A ticket charged by hand has its cashier: it stays."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT order_id, channel FROM panel_orders"
            " WHERE staff_ref IS NULL AND status = 'delivered'"
            " AND channel IN ('mostrador', 'whatsapp')"
        )
        paid = [(*_paid(order_id, channel), order_id) for order_id, channel in cursor.fetchall()]
        cursor.executemany(
            "UPDATE panel_orders SET payment_method = %s, staff_ref = %s WHERE order_id = %s", paid
        )


def sembrar_cortes(now):
    """Close every day until yesterday at eight at night, from the last close or six weeks back."""
    last = CashClose.objects.first()
    today = timezone.localtime(now).date()
    day = today - timedelta(days=CLOSES_DAYS)
    if last:
        day = max(day, timezone.localtime(last.until).date() + timedelta(days=1))
    while day < today:
        _close_the_day(timezone.make_aware(datetime.combine(day, CLOSES_AT)))
        day += timedelta(days=1)


def _close_the_day(until):
    opened = corte.open_close(until)
    sold = [one for one in opened.movements if one.sold_at <= until]
    ice = Decimal("180") if until.weekday() == 5 else Decimal("0")
    counted = {total.method: total.amount for total in corte.totals_by_method(sold)}
    counted[CashMethod.CASH] += CHANGE - ice + SLIPS[until.toordinal() % len(SLIPS)]
    corte.close(
        number=opened.number,
        seen=[(one.order_id, one.kind) for one in sold],
        counted={method: max(amount, Decimal("0")) for method, amount in counted.items()},
        by_name="Rosario Medina",
        opening_cash=CHANGE,
        cash_out=ice,
        cash_out_reason="Hielo" if ice else "",
        now=until,
    )
