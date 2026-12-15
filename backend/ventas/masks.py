"""What the admin shows of personal data: enough to recognise it, never the whole of it."""

import re

# Four bullets: what stands for the digits of a phone that are not shown.
MASK = "••••"


def mask_phone(value: str | None) -> str:
    """Return a phone as its last four digits behind a mask, or just the mask when it is short.

    "+52 444 123 4567" is shown as "•••• 4567". A phone with no more than four digits would give
    itself away whole, so it shows only the mask, and a missing one shows a dash.
    """
    digits = re.sub(r"\D", "", value or "")
    if not digits:
        return "—"
    if len(digits) <= 4:
        return MASK
    return f"{MASK} {digits[-4:]}"
