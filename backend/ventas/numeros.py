"""A number as a person types it, commas of the thousands included."""

import re

from django import forms

GROUPED = re.compile(r"[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?")


def ungroup(value):
    """«$20,000», the way the store writes it, as «20000». Anything else stays as it was typed.

    Only a whole group is a comma of thousands: «1,5» is not read as fifteen, it is refused.
    """
    if not isinstance(value, str):
        return value
    typed = value.strip().removeprefix("$").strip()
    return typed.replace(",", "") if GROUPED.fullmatch(typed) else typed


class AmountField(forms.DecimalField):
    """A decimal that also takes the commas of the thousands."""

    def to_python(self, value):
        return super().to_python(ungroup(value))
