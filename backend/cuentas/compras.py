"""What an account has bought: the one place that says which orders are its own."""

import uuid

from django.db.models import Q

from ventas.models import OrderAccount, PanelOrder, PhonePoints


def compras_de(account: uuid.UUID):
    """The orders of `account`, newest first.

    An online order carries the account. A counter sale does not: it is of the account once its
    points were credited there, which takes a cashier who confirmed it with the person and a paid
    order. One that is still waiting for its payment is not a purchase yet.
    """
    online = OrderAccount.objects.filter(account_id=account).values("order_id")
    counter = PhonePoints.objects.filter(account_id=account, credited_at__isnull=False)
    return PanelOrder.objects.filter(
        Q(pk__in=online) | Q(pk__in=counter.values("order_id"))
    ).order_by("-created_at", "-order_id")
