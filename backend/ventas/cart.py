"""The cart of the sale at the counter, kept in the session of the panel admin.

A line has the shape that the cart of the store and the `p_items` of the Postgres functions share
(contract D7): `{product_id, mode, amount, unit, thickness_in, note}`. A money line of the public
store adds `amount_currency`, the currency it was typed in (MXN or USD), so 10 USD stay 10 USD
whatever currency the cart is shown in (Eduardo's rule 6). A line without it is read in the
currency of the cart, as before. It holds what the staff
asked for and never a price or a total, so there is nothing in it that could be edited to pay
less: every number on the page and in the order comes from the quote of the store.

One line per product. Adding a product that is already in the cart replaces its line.
"""

import uuid
from decimal import Decimal

SESSION_KEY = "ventas_cart"
# The customer registered at the counter that the open ticket is for: only the id, never the data.
CUSTOMER_KEY = "ventas_cliente"
# The key of the open ticket: it lives and dies with the counter cart, so charging it twice is
# one sale (`services.register_ticket`).
TICKET_KEY = "ventas_clave"
# The cart of the public store, apart from the counter cart of the panel.
PUBLIC_SESSION_KEY = "tienda_cart"
# The functions of the store refuse an order of more than 50 lines (`too_many_lines`).
MAX_LINES = 50
LINE_KEYS = frozenset({"product_id", "mode", "amount", "unit", "thickness_in", "note"})
MONEY_LINE_KEYS = LINE_KEYS | {"amount_currency"}
CURRENCIES = ("MXN", "USD")


class CartFull(Exception):
    """The cart already has MAX_LINES lines and the new one is not a replacement."""


def _number(value):
    """Write a number as text with no trailing zeros: `1.50` and `100` stay `1.5` and `100`."""
    return format(Decimal(str(value)).normalize(), "f")


def make_line(
    product_id, mode, amount, unit=None, thickness_in=None, note=None, amount_currency=None
):
    """Build a line of the cart from what the form of the page gave."""
    line = {
        "product_id": int(product_id),
        "mode": mode,
        "amount": _number(amount),
        "unit": unit or None,
        "thickness_in": None if thickness_in in (None, "") else _number(thickness_in),
        "note": note or None,
    }
    if mode == "money" and amount_currency in CURRENCIES:
        line["amount_currency"] = amount_currency
    return line


def _is_line(value):
    if not isinstance(value, dict) or not isinstance(value.get("product_id"), int):
        return False
    if set(value) == LINE_KEYS:
        return True
    return (
        set(value) == MONEY_LINE_KEYS
        and value["mode"] == "money"
        and value["amount_currency"] in CURRENCIES
    )


def lines(session):
    """Return the lines of the cart, in the order they were added."""
    held = session.get(SESSION_KEY, [])
    return [line for line in held if _is_line(line)] if isinstance(held, list) else []


def get(session, product_id):
    """Return the line of a product, or None."""
    return next((line for line in lines(session) if line["product_id"] == product_id), None)


def put(session, line):
    """Add a line, or replace the one of the same product where it is."""
    held = lines(session)
    for position, existing in enumerate(held):
        if existing["product_id"] == line["product_id"]:
            held[position] = line
            break
    else:
        if len(held) >= MAX_LINES:
            raise CartFull
        held.append(line)
    # A new list each time: the session only notices what is assigned to it.
    session[SESSION_KEY] = held
    if not isinstance(session, PublicSlot):
        session.setdefault(TICKET_KEY, str(uuid.uuid4()))


def remove(session, product_id):
    """Take the line of a product out. Say whether it was there."""
    held = lines(session)
    kept = [line for line in held if line["product_id"] != product_id]
    session[SESSION_KEY] = kept
    if not kept and not isinstance(session, PublicSlot):
        session.pop(TICKET_KEY, None)
    return len(kept) != len(held)


def clear(session):
    session.pop(SESSION_KEY, None)
    if not isinstance(session, PublicSlot):
        session.pop(TICKET_KEY, None)


def ticket_key(session):
    """The key of the open ticket, or None."""
    return session.get(TICKET_KEY)


def renew_ticket_key(session):
    session[TICKET_KEY] = str(uuid.uuid4())


def customer_id(session):
    """Return the id of the customer the open ticket is for, or None."""
    return session.get(CUSTOMER_KEY)


def set_customer(session, customer_id):
    session[CUSTOMER_KEY] = customer_id


def drop_customer(session):
    session.pop(CUSTOMER_KEY, None)


class PublicSlot:
    """The session seen through the public key, so the store's cart keeps these same rules.

    It holds the lines and nothing else: the key and the customer of a ticket are the counter's.
    """

    def __init__(self, session):
        self._session = session

    @staticmethod
    def _slot(key):
        if key != SESSION_KEY:
            raise KeyError(key)
        return PUBLIC_SESSION_KEY

    def get(self, key, default=None):
        return self._session.get(self._slot(key), default)

    def __setitem__(self, key, value):
        self._session[self._slot(key)] = value

    def pop(self, key, default=None):
        return self._session.pop(self._slot(key), default)


def public_lines(session):
    """The lines of the public store's cart in `session`."""
    return lines(PublicSlot(session))
