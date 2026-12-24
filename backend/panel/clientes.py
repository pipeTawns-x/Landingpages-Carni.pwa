"""How a customer is shown in the panel: a phone is personal data, so only its end is shown."""


def mask_phone(phone):
    """`···4321`: only the last four digits of a phone, empty when there is none."""
    digits = "".join(ch for ch in phone if ch.isdigit())
    return f"···{digits[-4:]}" if digits else ""
