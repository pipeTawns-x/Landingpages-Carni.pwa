"""Points by phone number, as at Oxxo.

A counter sale that only knows the phone earns its points for that phone (`PhonePoints`, a managed
table of the `django` schema). If a web account owns the phone, the points go to the account
through the existing `adjust_loyalty_points` door of 20261128000010; if not, they wait and the
claim step moves them when the account appears. One award per order, always.

Phone numbers are personal data: never put one in a URL, a token or a log line (`mask_phone`). The
one exception is the `wa.me` link of an invitation (`clientes.views.invitation_link`): WhatsApp
takes the number from the address, and only the cashier who has just typed it gets that link.
"""

import hmac
import logging
import re
import uuid
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal

from django.core import signing
from django.db import IntegrityError, connection, transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.crypto import salted_hmac

from ventas import services
from ventas.models import (
    LoyaltyCustomer,
    LoyaltyMovement,
    LoyaltySettings,
    LoyaltyTier,
    PhonePoints,
)

logger = logging.getLogger("ventas.puntos_telefono")

NOTE_PREFIX = "phone-points:"
_VALID = re.compile(r"[2-9][0-9]{9}")


class InvalidPhone(ValueError):
    """The text is not a Mexican phone number."""


def normalize_phone(raw):
    """The canonical form of a Mexican phone: ten digits, or None when `raw` is empty.

    Accepts spaces, dots, dashes and parentheses, the +52 / 52 country code (with or without the
    old mobile 1), and the old 044 / 045 / 01 dialing prefixes. Anything else raises InvalidPhone.
    """
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    digits = re.sub(r"[\s.\-()]", "", text)
    if digits.startswith("+"):
        digits = digits[1:]
    if not digits.isascii() or not digits.isdigit():
        raise InvalidPhone("a phone has digits only")
    if len(digits) == 13 and digits.startswith(("521", "044", "045")):
        digits = digits[3:]
    elif len(digits) == 12 and digits.startswith(("52", "01")):
        digits = digits[2:]
    if not _VALID.fullmatch(digits):
        raise InvalidPhone("a Mexican phone has ten digits and does not start with 0 or 1")
    return digits


def mask_phone(phone):
    """What may be shown or logged: every digit but the last two hidden."""
    return "*" * (len(phone) - 2) + phone[-2:]


@dataclass(frozen=True)
class AccountMatch:
    """A web account found by phone: its id (never shown) and the masked name the cashier reads."""

    id: uuid.UUID
    masked_name: str


def find_account_by_phone(phone) -> AccountMatch | None:
    """The web account registered with `phone`, through the Postgres door
    `public.find_account_by_phone` (migration 20261212000001). Django cannot read `profiles`, and
    the door masks the name inside the database, so the full name never reaches Django.

    The phone of a profile is self-asserted: a match is a candidate the cashier must confirm with
    the customer (`sign_account_match` / `confirmed_account`), never proof of ownership.

    None when there is no match, the match is not confirmable (NULL mask), off Postgres (SQLite in
    tests), or on any database error: the lookup never fails a sale, and the log never carries the
    phone.
    """
    if connection.vendor != "postgresql":
        return None
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT account_id, masked_name FROM public.find_account_by_phone(%s)", [phone]
            )
            row = cursor.fetchone()
    except Exception:  # noqa: BLE001 - a failed lookup must not undo a paid sale
        logger.warning(
            "Account lookup by phone failed; the points wait on the phone", exc_info=False
        )
        return None
    if not row or row[0] is None or not row[1]:
        return None
    account = row[0] if isinstance(row[0], uuid.UUID) else uuid.UUID(str(row[0]))
    return AccountMatch(account, row[1])


MATCH_SALT = "ventas.puntos_telefono.account-match"
MATCH_MAX_AGE = 15 * 60


def _digest(value):
    """A digest only this server can compute: ten digits are few enough to try them all."""
    return salted_hmac(MATCH_SALT, str(value), algorithm="sha256").hexdigest()


def sign_account_match(phone, account_id) -> str:
    """The token of a lookup: a digest of the normalized phone and one of the account id, signed.

    Signing does not hide what it signs, so neither the phone nor the raw id goes in: the browser
    cannot read them, nor choose the account."""
    return signing.dumps(
        {"p": _digest(normalize_phone(phone)), "a": _digest(account_id)}, salt=MATCH_SALT
    )


def confirmed_account(token, phone) -> uuid.UUID | None:
    """The account id a cashier-confirmed token stands for, or None.

    The token must be authentic, at most `MATCH_MAX_AGE` seconds old and issued for this same
    phone; the phone is then looked up again, and the id is returned only when the account found
    now is the one the token was issued for (a profile may have changed in between).
    """
    if not isinstance(token, str) or not token:
        return None
    try:
        payload = signing.loads(token, salt=MATCH_SALT, max_age=MATCH_MAX_AGE)
        canonical = normalize_phone(phone)
    except (signing.BadSignature, InvalidPhone):
        return None
    if not isinstance(payload, dict) or canonical is None:
        return None
    if not hmac.compare_digest(str(payload.get("p")), _digest(canonical)):
        return None
    match = find_account_by_phone(canonical)
    if match is None:
        return None
    if not hmac.compare_digest(str(payload.get("a")), _digest(match.id)):
        return None
    return match.id


@dataclass(frozen=True)
class AwardResult:
    outcome: str
    points: int = 0
    entry: PhonePoints | None = None


@dataclass(frozen=True)
class ClaimResult:
    claimed: int = 0
    points: int = 0
    failed: int = 0


def _money(value):
    if isinstance(value, float):
        raise TypeError("money is never a float; pass a Decimal or a string")
    return Decimal(value)


def _spend_before(phone, account_id):
    """What the customer already spent: the account's delivered orders plus the phone's own."""
    spend = PhonePoints.objects.filter(phone=phone).aggregate(t=Sum("order_total"))["t"]
    spend = spend or Decimal("0")
    if account_id is not None:
        customer = LoyaltyCustomer.objects.filter(pk=account_id).first()
        if customer is not None:
            spend += customer.lifetime_spend_mxn
    return spend


def _points_for(total, spend, settings):
    """The rule of `award_order_points`: the level the spend reached BEFORE this order, then
    floor(total x earn_pct / 100 / point_value). 0 means not eligible."""
    if total < settings.min_order_mxn:
        return 0
    tier = LoyaltyTier.objects.filter(min_spend_mxn__lte=spend).order_by("-min_spend_mxn").first()
    if tier is None:
        return 0
    raw = total * tier.earn_pct / Decimal(100) / settings.point_value_mxn
    return int(raw.to_integral_value(rounding=ROUND_FLOOR))


def _credit(entry, account_id, staff_ref, gateway):
    """Move one row to the account. True when it is credited (now, or before a lost answer)."""
    note = f"{NOTE_PREFIX}{entry.pk}"
    try:
        already = LoyaltyMovement.objects.filter(user_id=account_id, note=note).exists()
        if not already:
            gateway = gateway or services.get_gateway()
            gateway.adjust_loyalty_points(account_id, entry.points, note, staff_ref or "panel")
    except (services.GatewayError, services.GatewayUnavailable):
        logger.warning(
            "Points of the phone %s (entry %s) stay pending; try again later",
            mask_phone(entry.phone),
            entry.pk,
        )
        return False
    PhonePoints.objects.filter(pk=entry.pk, status=PhonePoints.Status.PENDING).update(
        status=PhonePoints.Status.CREDITED, account_id=account_id, credited_at=timezone.now()
    )
    entry.refresh_from_db()
    return True


def award_phone_points(
    order_id, phone, total, *, staff_ref, gateway=None, find_account=None
) -> AwardResult:
    """Record the points of a counter sale for its phone. Safe to call twice for one order.

    `find_account(phone) -> uuid | None` says whether a web account owns the phone (the door for
    it is a decision of Eduardo; without it the points wait on the phone). Outcomes:
    awarded_to_phone | credited_to_account | already_awarded | not_eligible | program_inactive |
    no_phone | invalid_phone.
    """
    total = _money(total)
    try:
        canonical = normalize_phone(phone)
    except InvalidPhone:
        return AwardResult("invalid_phone")
    if canonical is None:
        return AwardResult("no_phone")
    settings = LoyaltySettings.objects.filter(pk=True).first()
    if settings is None or not settings.is_active:
        return AwardResult("program_inactive")
    if PhonePoints.objects.filter(order_id=order_id).exists():
        return AwardResult("already_awarded")
    account_id = find_account(canonical) if find_account else None
    points = _points_for(total, _spend_before(canonical, account_id), settings)
    if points <= 0:
        return AwardResult("not_eligible")
    try:
        with transaction.atomic():
            entry = PhonePoints.objects.create(
                phone=canonical,
                order_id=order_id,
                order_total=total,
                points=points,
                staff_ref=(staff_ref or "")[:100],
            )
    except IntegrityError:
        return AwardResult("already_awarded")
    if account_id is not None and _credit(entry, account_id, staff_ref, gateway):
        return AwardResult("credited_to_account", points, entry)
    return AwardResult("awarded_to_phone", points, entry)


def claim_phone_points(phone, account_id, *, staff_ref, gateway=None) -> ClaimResult:
    """Move every pending row of `phone` to the account. Safe to call again: a credited row is
    never credited twice, and a row whose door call failed stays pending for the next try.

    The caller must have proved that the account owns the phone (see the contract, section 7).
    """
    canonical = normalize_phone(phone)
    if canonical is None:
        raise InvalidPhone("a phone is required")
    claimed = points = failed = 0
    pending = PhonePoints.objects.filter(phone=canonical, status=PhonePoints.Status.PENDING)
    for entry in pending.order_by("id"):
        if _credit(entry, account_id, staff_ref, gateway):
            claimed += 1
            points += entry.points
        else:
            failed += 1
    return ClaimResult(claimed, points, failed)
