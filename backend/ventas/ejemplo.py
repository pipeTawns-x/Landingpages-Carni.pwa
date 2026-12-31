"""The invented money of the example store: how its sales were paid, to whom, its closes, and what
its purchases cost and who they were bought from.

`preview_seed` draws the sales and this says how each one was paid, always the same way for the
same order, so running it again changes nothing. Only the throwaway SQLite of the preview, which
stands in for the database that writes the orders in production, goes through here.
"""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db import connection, models
from django.utils import timezone

from inventory.search import clean_text
from ventas import corte
from ventas.models import CashClose, CashMethod, PurchaseLot, StockMovement, Supplier

CASHIERS = tuple(
    f"00000000-0000-4000-8000-{number:012d}" for number in (5, 4, 6)
)  # Ana, Luis and Marta (cuentas.ejemplo)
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

SUPPLIERS = ("Rastro Municipal", "Carnes del Bajío", "Ganadera Potosina")
# What an invented purchase cost, of what it sells for today.
COST = Decimal("0.6")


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


def one_spaced(name):
    """A name as it is kept: no spaces around and one between words."""
    return " ".join((name or "").split())


def supplier_called(name, write=True):
    """The supplier with that name, accents and capitals aside; written when it is new."""
    name = one_spaced(name)
    if not name:
        return None
    for one in Supplier.objects.all():
        if clean_text(one.name) == clean_text(name):
            return one
    if not write:
        return None
    new = Supplier(name=name)
    models.Model.save(new)
    return new


def sembrar_compras():
    """Write the lot of each purchase that has none yet: what it cost and who it came from."""
    written = set(PurchaseLot.objects.values_list("pk", flat=True))
    bought = StockMovement.objects.filter(reason="purchase", lot_id__isnull=False)
    for one in bought.select_related("product").order_by("lot_id"):
        if one.lot_id in written:
            continue
        cost = (one.product.price_per_kg * one.delta * COST).quantize(Decimal("0.01"))
        lot = PurchaseLot(
            pk=one.lot_id,
            supplier=supplier_called(SUPPLIERS[one.lot_id % len(SUPPLIERS)]),
            total_cost=cost,
            created_at=one.created_at,
        )
        models.Model.save(lot, force_insert=True)
