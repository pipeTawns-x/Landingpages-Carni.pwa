"""How the store is used: when people buy, who comes back, how they receive it, what went back.

Counts over the orders of a period, for the charts of the home. A phone tells one customer from
another (Eduardo: the phone identifies the customer, never the name) and it stays here: what comes
out are counts, without a phone, a name or an order id.
"""

import re
from collections import Counter
from decimal import Decimal

from ventas import domain
from ventas.models import OrderRefund, PanelOrder

# A Mexican phone without its country code. The same one arrives as "+52 444..." or "444...".
PHONE_DIGITS = 10
COUNTER = "mostrador"
CENTS = Decimal(100)


def phone_key(phone):
    """The digits that identify a customer, or "" when there is no whole phone to tell them by."""
    digits = re.sub(r"\D", "", phone or "")
    return digits[-PHONE_DIGITS:] if len(digits) >= PHONE_DIGITS else ""


def busy_hours(moments):
    """How many orders came in at each hour of each day of the week (0 is Monday), local time."""
    counts = Counter((moment.weekday(), moment.hour) for moment in moments)
    return [
        {"dia": day, "hora": hour, "pedidos": count}
        for (day, hour), count in sorted(counts.items())
    ]


def ways_out(orders):
    """How the orders left the store, the most common way first. `orders` are (channel, type).

    A counter sale is saved as a pick-up, so it is told apart by its channel.
    """
    names = {**domain.DELIVERY_LABELS, COUNTER: domain.CHANNEL_LABELS[COUNTER]}
    counts = Counter(COUNTER if channel == COUNTER else way for channel, way in orders)
    rows = [
        {"tipo": way, "nombre": names.get(way, way), "pedidos": count}
        for way, count in counts.items()
    ]
    return sorted(rows, key=lambda row: (-row["pedidos"], row["nombre"]))


def customers(phones, before):
    """The customers of a period: who had bought before it began, who is new, who left no phone.

    `phones` has one entry per order. A customer with several orders is one customer; an order
    without a phone cannot be told whose it is, so it is counted as an order.
    """
    keys = [phone_key(phone) for phone in phones]
    current = {key for key in keys if key}
    known = set()
    if current:
        earlier = (
            PanelOrder.objects.filter(status__in=domain.SALE_STATUSES, created_at__lt=before)
            .exclude(customer_phone__isnull=True)
            .order_by()
            .values_list("customer_phone", flat=True)
            .distinct()
        )
        known = {phone_key(phone) for phone in earlier}
    back = len(current & known)
    return {"nuevos": len(current) - back, "regresan": back, "sin_telefono": keys.count("")}


def refunded(opens, closes):
    """The refunds that went through between two moments: how many and how much, in pesos.

    One in dollars is told at the rate its order was charged at.
    """
    rows = list(
        OrderRefund.objects.filter(
            status="succeeded", created_at__gte=opens, created_at__lt=closes
        ).values_list("order_id", "amount_minor", "currency")
    )
    abroad = [order_id for order_id, _, currency in rows if currency != "mxn"]
    rates = {}
    if abroad:
        rates = dict(
            PanelOrder.objects.filter(pk__in=abroad).values_list("order_id", "fx_rate_used")
        )
    total = Decimal(0)
    for order_id, amount_minor, currency in rows:
        rate = Decimal(1) if currency == "mxn" else rates.get(order_id) or Decimal(0)
        total += Decimal(amount_minor) / CENTS * rate
    return len(rows), total
