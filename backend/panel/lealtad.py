"""The loyalty program as Clientes shows it: its rules, its levels and the accounts with points.

Read only: the writes go through the `panel:lealtad_*` doors. A phone identifies a customer, never
the name, so nothing here joins an account to the orders of somebody called the same.
"""

from django.db import DatabaseError

from ventas.models import LoyaltyCustomer, LoyaltySettings, LoyaltyTier


def load_tiers():
    """The levels from the lowest to the highest; empty when the program tables are missing."""
    try:
        return list(LoyaltyTier.objects.order_by("min_spend_mxn"))
    except DatabaseError:
        return []


def load_settings():
    try:
        return LoyaltySettings.objects.filter(pk=True).first()
    except DatabaseError:
        return None


def load_accounts():
    """The customers with an account, the ones whose points can be moved, in alphabetical order."""
    try:
        return list(LoyaltyCustomer.objects.order_by("full_name"))
    except DatabaseError:
        return []
