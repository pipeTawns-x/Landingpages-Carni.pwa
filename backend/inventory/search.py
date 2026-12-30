"""Searching by text without minding capitals or accents: «carbon» finds «Carbón de Mezquite».

The rule is one function of the database, `clean_text` (supabase/migrations/20261230000001), and
both sides of a search go through it. SQLite, where the tests and the example store run, does not
have it: `teach_sqlite` gives it the same one in Python on every connection.
"""

import unicodedata

from django.db.models import F, Func, TextField, Value
from django.db.models.lookups import Contains


def clean_text(text):
    """No spaces at the ends, in capitals and without accents: what the database answers."""
    if text is None:
        return None
    letters = unicodedata.normalize("NFKD", text.strip(" "))
    return "".join(letter for letter in letters if not "\u0300" <= letter <= "\u036f").upper()


class CleanText(Func):
    function = "clean_text"
    arity = 1
    output_field = TextField()


def carries(field, text):
    """The condition «`field` carries `text`», for a filter."""
    return Contains(CleanText(F(field)), CleanText(Value(text)))


def teach_sqlite(connection, **kwargs):
    if connection.vendor == "sqlite":
        connection.connection.create_function("clean_text", 1, clean_text, deterministic=True)
