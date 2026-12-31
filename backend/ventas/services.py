"""The only door from `ventas` to the Postgres functions of the store.

Prices, discounts, stock and the exchange rate are decided by `public.quote_cart` and
`public.create_order_staff` (migration A2; the unpaid guest order `create_order_web` is retired by
rule 1: a web order is born only in the paid webhook),
never in Python. This module sends them what the staff asked for, as parameters and never as
SQL text, and reads back what they answer. The views reach
it through `get_gateway()`, which the tests replace with a double that applies the same cases file
as the SQL tests.

A rule of the store arrives as `RAISE EXCEPTION '<code>: <detail>'` (SQLSTATE P0001) and leaves
here as `GatewayError(code)`. Any other database failure leaves as `GatewayUnavailable`, which
says nothing of its cause: the cause is logged, not shown.
"""

import json
import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from django.db import Error as DatabaseError
from django.db import connection, transaction

logger = logging.getLogger("ventas.services")

# Every code the functions of the store raise (migrations A1-A2).
ERROR_CODES = (
    "sale_mode_not_allowed",
    "invalid_amount",
    "fx_unavailable",
    "product_not_found",
    "insufficient_stock",
    "invalid_transition",
    "refund_under_way",
    "too_many_lines",
    "too_many_pending",
    "not_authenticated",
    "invalid_items",
    "invalid_currency",
    "invalid_delivery_type",
    "notes_too_long",
    "order_not_found",
    "invalid_status",
    "below_minimum_order",
    "invalid_address",
    "address_too_long",
    "invalid_channel",
    "invalid_customer_name",
    "invalid_customer_phone",
    "invalid_payment_method",
    "invalid_staff_ref",
    "below_minimum_quantity",
    "note_too_long",
    "reason_required",
    "order_not_pending",
    "amount_mismatch",
    "invalid_expiry",
    "payment_not_found",
    "session_already_set",
    "invalid_provider",
    "unit_mismatch",
    "same_product",
    "invalid_customer",
    "invalid_session",
    "attempt_not_found",
    "invalid_availability",
    "invalid_time",
    "product_unavailable",
    "no_card_payment",
    "refund_exceeds_payment",
    "order_not_payable",
    "invalid_name",
    "duplicate_tier",
    "tier_not_found",
    "customer_not_found",
    "insufficient_points",
    "invalid_rate",
    "invalid_supplier",
    "supplier_not_found",
)
_CODE_PATTERN = re.compile(r"\b(" + "|".join(ERROR_CODES) + r")\b")
RULE_SQLSTATE = "P0001"
UNDEFINED_FUNCTION_SQLSTATE = "42883"
_MISSING_FUNCTION = re.compile(r"function ([\w.]+)\(")


class GatewayError(Exception):
    """The store refused: `code` says which of its rules."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


class GatewayUnavailable(Exception):
    """The database could not answer. The reason is in the log, never in the message."""

    def __init__(self):
        super().__init__("the database of the store is unavailable")


class GatewayFunctionMissing(GatewayUnavailable):
    """The database has no such function: a migration has not been applied there yet.

    It is an unavailable database for every caller that does not care, so the views that only
    catch `GatewayUnavailable` keep working; `function` names the missing one for the caller that
    has a fallback.
    """

    def __init__(self, function=""):
        super().__init__()
        self.function = function


@dataclass(frozen=True)
class QuoteLine:
    product_id: int
    sale_mode: str
    quantity_kg: Decimal
    pieces: int | None
    unit_price: Decimal
    line_total_mxn: Decimal
    discount_mxn: Decimal
    line_total_usd: Decimal | None
    warnings: list = field(default_factory=list)


@dataclass(frozen=True)
class Quote:
    lines: list
    total_mxn: Decimal
    total_usd: Decimal | None
    currency: str
    fx: dict | None


def _decimal(value):
    return None if value is None else Decimal(str(value))


def parse_quote(data):
    """Turn the jsonb that `quote_cart` returns (decoded or as text) into a `Quote`."""
    if isinstance(data, str | bytes):
        data = json.loads(data)
    lines = [
        QuoteLine(
            product_id=int(line["product_id"]),
            sale_mode=line["sale_mode"],
            quantity_kg=_decimal(line["quantity_kg"]),
            pieces=None if line.get("pieces") is None else int(line["pieces"]),
            unit_price=_decimal(line["unit_price"]),
            line_total_mxn=_decimal(line["line_total_mxn"]),
            discount_mxn=_decimal(line.get("discount_mxn") or "0"),
            line_total_usd=_decimal(line.get("line_total_usd")),
            warnings=list(line.get("warnings") or []),
        )
        for line in data.get("lines") or []
    ]
    return Quote(
        lines=lines,
        total_mxn=_decimal(data["total_mxn"]),
        total_usd=_decimal(data.get("total_usd")),
        currency=data.get("currency") or "MXN",
        fx=data.get("fx"),
    )


def _error_from(exc):
    """Translate a database error into a GatewayError or a GatewayUnavailable."""
    text = str(exc)
    cause = exc.__cause__
    # Only a `RAISE EXCEPTION` of the store (SQLSTATE P0001) is a rule; any other failure that
    # happens to mention a code word (a column name, say) stays an unavailable database.
    sqlstate = getattr(cause, "sqlstate", None)
    if sqlstate == RULE_SQLSTATE:
        known = _CODE_PATTERN.search(text)
        code = known.group(1) if known else text.split(":", 1)[0].strip()
        if code:
            return GatewayError(code)
    if sqlstate == UNDEFINED_FUNCTION_SQLSTATE:
        named = _MISSING_FUNCTION.search(text)
        logger.error("The database of the store has no such function: %s", text.splitlines()[0])
        return GatewayFunctionMissing(named.group(1) if named else "")
    # Where it was called from and not what the database said: its text may quote a phone.
    name = type(exc).__name__
    logger.error("The database of the store failed: %s %s", name, sqlstate, stack_info=True)
    return GatewayUnavailable()


def _blank_to_none(value):
    return value or None


class PostgresGateway:
    """The real gateway: one SQL statement per call, every value a parameter."""

    def _call(self, sql, params):
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                return cursor.fetchone()[0]
        except DatabaseError as exc:
            raise _error_from(exc) from None

    def quote_cart(self, items, currency="MXN"):
        result = self._call(
            "SELECT public.quote_cart(%s::jsonb, %s)", [json.dumps(list(items)), currency]
        )
        return parse_quote(result)

    def create_order_staff(
        self,
        *,
        items,
        customer_name,
        customer_phone,
        delivery_type,
        delivery_address,
        notes,
        channel,
        currency,
        payment_method,
        staff_ref,
    ):
        result = self._call(
            "SELECT public.create_order_staff("
            "p_items => %s::jsonb, p_customer_name => %s, p_customer_phone => %s, "
            "p_delivery_type => %s, p_delivery_address => %s::jsonb, p_notes => %s, "
            "p_channel => %s, p_currency => %s, p_payment_method => %s, p_staff_ref => %s)",
            [
                json.dumps(list(items)),
                customer_name,
                _blank_to_none(customer_phone),
                delivery_type,
                json.dumps(delivery_address or {}),
                _blank_to_none(notes),
                channel,
                currency,
                _blank_to_none(payment_method),
                staff_ref,
            ],
        )
        return result if isinstance(result, uuid.UUID) else uuid.UUID(str(result))

    def open_checkout_attempt(
        self,
        *,
        lines,
        shipping_mxn,
        currency,
        fx_rate,
        customer_name,
        customer_phone,
        user_id,
        delivery_type,
        delivery_address,
        notes,
        channel,
        provider,
    ):
        """Store the checkout attempt (rule 1: no order, no reservation, no stock until paid).

        Checks the lines Django closed (it never reprices) and the store minimum. Returns
        `attempt_id`, `total_mxn`, `total_usd`, `amount_minor`, `currency` and `checkout_minutes`.
        """
        result = self._call(
            "SELECT public.open_checkout_attempt(%s::jsonb, %s, %s, %s, %s, %s, %s::uuid, %s, "
            "%s::jsonb, %s, %s, %s)",
            [
                json.dumps(list(lines)),
                shipping_mxn,
                currency,
                fx_rate,
                customer_name,
                customer_phone,
                None if user_id is None else str(user_id),
                delivery_type,
                json.dumps(delivery_address or {}),
                _blank_to_none(notes),
                channel,
                provider,
            ],
        )
        data = json.loads(result) if isinstance(result, str | bytes) else result
        return {**data, "attempt_id": uuid.UUID(str(data["attempt_id"]))}

    def attach_checkout_attempt_session(self, attempt_id, session_id, expires_at):
        """Remember the provider's session of the attempt (the same session again is a no-op)."""
        return self._call(
            "SELECT public.attach_checkout_attempt_session(%s::uuid, %s, %s)",
            [str(attempt_id), session_id, expires_at],
        )

    def abandon_checkout_attempt(self, attempt_id):
        """The provider failed before a session existed. Returns abandoned, has_session,
        already_processed or unknown_attempt."""
        return self._call("SELECT public.abandon_checkout_attempt(%s::uuid)", [str(attempt_id)])

    def complete_checkout_attempt(
        self, event_id, session_id, attempt_id, amount_minor, currency, payment_intent
    ):
        """The paid webhook in one transaction: the order is born paid and the stock is deducted
        under row locks; a short line flags the order second batch (never refused).

        Returns `{outcome, order_id, second_batch}`; outcome is paid, duplicate_event,
        unknown_session, already_processed or mismatch."""
        result = self._call(
            "SELECT public.complete_checkout_attempt(%s, %s, %s::uuid, %s, %s, %s)",
            [
                event_id,
                session_id,
                None if attempt_id is None else str(attempt_id),
                amount_minor,
                currency,
                payment_intent,
            ],
        )
        return json.loads(result) if isinstance(result, str | bytes) else result

    def expire_checkout_attempt(self, event_id, session_id):
        """Close the attempt of an expired session: nothing to release. Returns expired,
        duplicate_event, unknown_session or already_processed."""
        return self._call("SELECT public.expire_checkout_attempt(%s, %s)", [event_id, session_id])

    def checkout_attempt_result(self, attempt_id):
        """How a checkout attempt ended, read through its door: the django role has no privilege
        on `checkout_attempts`. Returns `{"status": "open" | "expired" | "mismatch" |
        "abandoned" | "not_found"}`, or `{"status": "completed", "order_id", "public_ref",
        "second_batch"}`."""
        result = self._call("SELECT public.checkout_attempt_result(%s::uuid)", [str(attempt_id)])
        return json.loads(result) if isinstance(result, str | bytes) else result

    def request_order_refund(self, order_id, amount_minor, reason, staff_ref):
        """Reserve a refund of the card charge (20261128000005); Stripe is called after this
        commits. Returns `{refund_id, payment_intent_id, amount_minor, currency,
        idempotency_key}`."""
        result = self._call(
            "SELECT public.request_order_refund(%s::uuid, %s, %s, %s)",
            [str(order_id), amount_minor, reason, staff_ref],
        )
        return json.loads(result) if isinstance(result, str | bytes) else result

    def record_refund_result(self, refund_id, provider_refund_id, status, failure_code):
        """What Stripe answered: recorded, reversed (it had succeeded and the bank sent the money
        back), already_recorded or unknown_refund."""
        return self._call(
            "SELECT public.record_refund_result(%s, %s, %s, %s)",
            [refund_id, provider_refund_id, status, failure_code],
        )

    def issue_delivery_code(self, order_id, code_hmac, nonce, expires_at):
        """Store the HMAC and nonce of the code of a paid order (re-issue resets it)."""
        return self._call(
            "SELECT public.issue_delivery_code(%s::uuid, %s, %s, %s)",
            [str(order_id), code_hmac, nonce, expires_at],
        )

    def redeem_delivery_code(self, order_id, code_hmac, actor, channel):
        """Check a code under the order's lock: `{result, attempts_left?}`."""
        result = self._call(
            "SELECT public.redeem_delivery_code(%s::uuid, %s, %s, %s)",
            [str(order_id), code_hmac, actor, channel],
        )
        return json.loads(result) if isinstance(result, str | bytes) else result

    def record_payment_event(self, event_id, kind, order_id=None):
        """Remember a webhook event once: True the first time, False for a replay."""
        return bool(
            self._call(
                "SELECT public.record_payment_event(%s, %s, %s::uuid)",
                [event_id, kind, None if order_id is None else str(order_id)],
            )
        )

    def award_order_points(self, order_id, staff_ref, counter_week=0):
        """Points of a delivered order (20261128000010): `{outcome, points, tier}`; safe twice."""
        result = self._call(
            "SELECT public.award_order_points(%s::uuid, %s, %s)",
            [str(order_id), staff_ref, counter_week],
        )
        return json.loads(result) if isinstance(result, str | bytes) else result

    def set_store_minimums(self, pickup, delivery, staff_ref):
        """The minimum order by delivery type; the function checks both against the maximum."""
        return self._call(
            "SELECT public.set_store_minimums(%s, %s, %s)", [pickup, delivery, staff_ref]
        )

    def set_loyalty_settings(self, point_value_mxn, min_order_mxn, is_active, staff_ref):
        result = self._call(
            "SELECT public.set_loyalty_settings(%s, %s, %s, %s)",
            [point_value_mxn, min_order_mxn, is_active, staff_ref],
        )
        return json.loads(result) if isinstance(result, str | bytes) else result

    def save_loyalty_tier(self, tier_id, name, min_spend_mxn, earn_pct, staff_ref):
        return self._call(
            "SELECT public.save_loyalty_tier(%s, %s, %s, %s, %s)",
            [tier_id, name, min_spend_mxn, earn_pct, staff_ref],
        )

    def delete_loyalty_tier(self, tier_id, staff_ref):
        return self._call("SELECT public.delete_loyalty_tier(%s, %s)", [tier_id, staff_ref])

    def adjust_loyalty_points(self, user_id, points, note, staff_ref):
        return self._call(
            "SELECT public.adjust_loyalty_points(%s::uuid, %s, %s, %s)",
            [str(user_id), points, note, staff_ref],
        )

    def settle_refund(self, order_id):
        """refund_pending -> refunded once the provider accepted the refund."""
        return self._call("SELECT public.settle_refund(%s::uuid)", [str(order_id)])

    def set_product_availability(self, product_id, state, hhmm, staff_ref):
        """Mark when a product can be ordered (20261128000003). Returns `{product_id,
        availability, available_from}`."""
        result = self._call(
            "SELECT public.set_product_availability(%s, %s, %s, %s)",
            [product_id, state, hhmm, staff_ref],
        )
        return json.loads(result) if isinstance(result, str | bytes) else result

    def cut_product_stock(self, source_id, source_qty, outputs, note, staff_ref):
        """Cut one product into others (20261128000008): `{source_stock, outputs}`."""
        result = self._call(
            "SELECT public.cut_product_stock(%s, %s, %s::jsonb, %s, %s)",
            [source_id, source_qty, json.dumps(list(outputs)), note, staff_ref],
        )
        return json.loads(result) if isinstance(result, str | bytes) else result

    def change_product_stock(self, product_id, mode, qty, reason, staff_ref):
        """Set, add or remove the stock of one product (20261126000001); the new stock."""
        return self._call(
            "SELECT public.change_product_stock(%s, %s, %s, %s, %s)",
            [product_id, mode, qty, reason, staff_ref],
        )

    def transfer_product_stock(self, from_id, to_id, qty, to_qty, reason, staff_ref):
        """Move stock between two products (20261126000001); both new stocks, as text."""
        result = self._call(
            "SELECT public.transfer_product_stock(%s, %s, %s, %s, %s, %s)",
            [from_id, to_id, qty, to_qty, reason, staff_ref],
        )
        return json.loads(result) if isinstance(result, str | bytes) else result

    def panel_kpis(self):
        """The numbers of the home of the panel (shape D4), money and kilos as text."""
        result = self._call("SELECT public.panel_kpis()", [])
        return json.loads(result) if isinstance(result, str | bytes) else result

    def set_order_status(self, order_id, status, actor=None):
        """Move an order; the function checks the transition and moves the stock."""
        return self._call(
            "SELECT public.set_order_status(%s::uuid, %s, %s)", [str(order_id), status, actor]
        )

    def current_fx(self):
        """The rate in force, read from the view `current_fx` (D8), numbers and date decoded.

        `status` is "ok", "stale" (older than four days) or "missing" (no rate at all: then the
        numbers are None). `updated_at` is when the row in force was written (a manual rate
        saved again the same day moves it). The view does not carry that column, so the row is
        found by its day and source: the constraint `fx_rates_fetched_on_source_key` (UNIQUE
        (fetched_on, source), supabase/migrations/20261113000001_comercio_v1_esquema.sql:327)
        makes that subquery return at most one row.
        """
        result = self._call(
            "SELECT jsonb_build_object('status', f.status, 'rate', f.rate::text, "
            "'buffer_pct', f.buffer_pct::text, 'house_rate', f.house_rate::text, "
            "'fetched_on', f.fetched_on::text, 'source', f.source, "
            "'updated_at', (SELECT r.created_at FROM public.fx_rates r "
            "WHERE r.fetched_on = f.fetched_on AND r.source = f.source)) "
            "FROM public.current_fx f LIMIT 1",
            [],
        )
        data = json.loads(result) if isinstance(result, str | bytes) else result
        fetched_on = data.get("fetched_on")
        updated_at = data.get("updated_at")
        return {
            "status": data["status"],
            "rate": _decimal(data.get("rate")),
            "buffer_pct": _decimal(data.get("buffer_pct")),
            "house_rate": _decimal(data.get("house_rate")),
            "fetched_on": date.fromisoformat(fetched_on) if fetched_on else None,
            "source": data.get("source"),
            "updated_at": datetime.fromisoformat(updated_at) if updated_at else None,
        }

    def set_manual_fx_rate(self, rate, buffer_pct=None, staff_ref=None):
        """Write the rate of the owner for today (one per day); the function checks the range."""
        return self._call(
            "SELECT public.set_manual_fx_rate(%s, %s, %s)", [rate, buffer_pct, staff_ref]
        )

    def record_fx_rate(self, rate, source, fetched_on):
        """Record the rate a public source gave for a day; the function checks all three."""
        return self._call("SELECT public.record_fx_rate(%s, %s, %s)", [rate, source, fetched_on])

    def register_purchase(
        self, product_id, qty, total_cost, note=None, staff_ref=None, supplier=None
    ):
        """Record a purchase lot; the function applies the yield, the cost and the stock."""
        note, supplier = _blank_to_none(note), _blank_to_none(supplier)
        return self._call(
            "SELECT public.register_source_entry(%s, %s, %s, %s, %s, %s)",
            [product_id, qty, total_cost, supplier, note, staff_ref],
        )

    def register_lot(
        self,
        product_id,
        pieces,
        piece_weight_kg,
        total_cost,
        note=None,
        staff_ref=None,
        supplier=None,
    ):
        """Record a bag counted by the piece; the function prices each piece from its weight."""
        lot = [product_id, pieces, piece_weight_kg, total_cost, _blank_to_none(note), staff_ref]
        return self._call(
            "SELECT public.set_lot_supplier(public.register_lot(%s, %s, %s, %s, %s, %s), %s)",
            [*lot, _blank_to_none(supplier)],
        )

    def rename_supplier(self, supplier_id, name):
        """Correct a supplier's name; return the one that stays (another, when two become one)."""
        return self._call("SELECT public.rename_supplier(%s, %s)", [supplier_id, name])

    def cut_lot(self, source_lot_id, pieces, outputs, note=None, staff_ref=None):
        """Cut pieces of a lot into other products; return the ids of the new lots.

        `outputs` is a list of {product_id, pieces, piece_weight_kg}; the weight travels as text
        so the function receives the exact decimal that was typed.
        """
        return self._call(
            "SELECT public.cut_lot(%s, %s, %s::jsonb, %s, %s)",
            [source_lot_id, pieces, json.dumps(outputs), _blank_to_none(note), staff_ref],
        )

    def open_lots(self):
        """The piece lots that still have pieces, with what one piece costs today.

        Read from the view `panel_open_lots`, by product and oldest first. Numbers travel as text
        so they come back as exact decimals.
        """
        result = self._call(
            "SELECT coalesce(jsonb_agg(jsonb_build_object("
            "'lot_id', v.lot_id, 'product_id', v.product_id, 'product_name', v.product_name, "
            "'piece_weight_kg', v.piece_weight_kg::text, 'pieces_left', v.pieces_left, "
            "'price_per_piece', v.price_per_piece::text, 'source_lot_id', v.source_lot_id, "
            "'created_at', v.created_at) "
            "ORDER BY v.product_name, v.created_at, v.lot_id), '[]'::jsonb) "
            "FROM public.panel_open_lots v",
            [],
        )
        rows = json.loads(result) if isinstance(result, str | bytes) else result
        return [
            {
                **row,
                "piece_weight_kg": _decimal(row.get("piece_weight_kg")),
                "price_per_piece": _decimal(row.get("price_per_piece")),
            }
            for row in rows
        ]

    def adjust_stock(self, product_id, new_stock, reason, staff_ref=None):
        """Set the stock to a physical count; the function records the difference and why."""
        return self._call(
            "SELECT public.adjust_stock(%s, %s, %s, %s)",
            [product_id, new_stock, reason, staff_ref],
        )

    def order_lots(self, order_id):
        """Which lots served each line of one order, from the view `panel_order_lots`.

        `line_no` is the position of the line in `PanelOrder.lines`, starting at 1. Weights travel
        as text so they come back as exact decimals.
        """
        result = self._call(
            "SELECT coalesce(jsonb_agg(jsonb_build_object("
            "'line_no', v.line_no, 'lot_id', v.lot_id, 'product_id', v.product_id, "
            "'product_name', v.product_name, 'pieces', v.pieces, "
            "'piece_weight_kg', v.piece_weight_kg::text, 'returned', v.returned) "
            "ORDER BY v.line_no, v.lot_id), '[]'::jsonb) "
            "FROM public.panel_order_lots v WHERE v.order_id = %s",
            [str(order_id)],
        )
        rows = json.loads(result) if isinstance(result, str | bytes) else result
        return [{**row, "piece_weight_kg": _decimal(row.get("piece_weight_kg"))} for row in rows]

    def recent_purchases(self, limit=20):
        """The latest lots against what their product sold since, newest first.

        Read from the view `panel_purchase_performance`. Numbers travel as text so they come
        back as exact decimals, never as floats.
        """
        result = self._call(
            "SELECT coalesce(jsonb_agg(row ORDER BY row->>'created_at' DESC), '[]'::jsonb) FROM ("
            "SELECT jsonb_build_object('lot_id', v.lot_id, 'product_name', v.product_name, "
            "'created_at', v.created_at, 'qty', v.qty::text, 'total_cost', v.total_cost::text, "
            "'unit_cost', v.unit_cost::text, 'expected_revenue', v.expected_revenue::text, "
            "'expected_margin', v.expected_margin::text, "
            "'expected_margin_pct', v.expected_margin_pct::text, "
            "'sold_qty', v.sold_qty::text, 'sold_revenue', v.sold_revenue::text) AS row "
            "FROM public.panel_purchase_performance v "
            "ORDER BY v.created_at DESC, v.lot_id DESC LIMIT %s) t",
            [limit],
        )
        rows = json.loads(result) if isinstance(result, str | bytes) else result
        numbers = (
            "qty",
            "total_cost",
            "unit_cost",
            "expected_revenue",
            "expected_margin",
            "expected_margin_pct",
            "sold_qty",
            "sold_revenue",
        )
        return [
            {
                **row,
                **{key: _decimal(row.get(key)) for key in numbers},
                "created_at": datetime.fromisoformat(row["created_at"]),
            }
            for row in rows
        ]


_gateway = None


def get_gateway():
    """Return the one gateway of the process."""
    global _gateway
    if _gateway is None:
        _gateway = PostgresGateway()
    return _gateway


def register_staff_sale(*, channel, items, staff_ref, **order):
    """Store a sale of the staff, for both doors of the counter. Return `(order_id, paid)`.

    At the counter (`mostrador`) the money is already in hand, so the order is created and
    confirmed in one transaction: if the store refuses the confirmation (no stock left since the
    quote, say) or cannot answer, nothing is stored. A WhatsApp order is not paid yet: it stays
    pending until somebody confirms its payment in Pedidos.
    """
    gateway = get_gateway()
    paid = channel == "mostrador"
    try:
        with transaction.atomic():
            order_id = gateway.create_order_staff(
                channel=channel, items=items, staff_ref=staff_ref, **order
            )
            if paid:
                gateway.set_order_status(order_id, "confirmed", staff_ref)
    except DatabaseError as exc:
        # Opening or committing the transaction failed: outside any call of the gateway.
        raise _error_from(exc) from None
    return order_id, paid


class KeyReused(Exception):
    """The key of a ticket came again with another ticket."""


def ticket_key(raw):
    """The key a register sent for its ticket, or None when it sent none.

    Raise `ValueError` for anything that is not a UUID written as text.
    """
    if raw is None or raw == "":
        return None
    if not isinstance(raw, str) or len(raw) > 36:
        raise ValueError("not a ticket key")
    return uuid.UUID(raw)


def ticket_fingerprint(lines, channel, phone) -> str:
    """A digest of what makes two charges the same ticket."""
    from django.utils.crypto import salted_hmac

    ticket = json.dumps([lines, channel, phone], sort_keys=True, default=str)
    return salted_hmac("ventas.ticket", ticket, algorithm="sha256").hexdigest()


def sold_ticket(key, fingerprint):
    """The sale already stored under this key, or None. Raise `KeyReused` for another ticket."""
    from ventas.models import ChargeKey

    row = None if key is None else ChargeKey.objects.filter(key=key).first()
    if row is not None and row.fingerprint != fingerprint:
        raise KeyReused
    return row


def register_ticket(*, key, fingerprint, quote, **sale):
    """`register_staff_sale`, once per key. Return `(order_id, paid, quote)`.

    The key is written in the same transaction as the order, so there is never one without the
    other. Of two requests at once, the second waits on the unique key and then reads the row of
    the first; one refused because the first took the stock reads it too. `quote` is what the
    first answer prints, kept for the next ones.
    """
    from ventas.models import ChargeKey

    if key is None:
        return (*register_staff_sale(**sale), quote)
    try:
        with transaction.atomic():
            row, fresh = ChargeKey.objects.get_or_create(
                key=key, defaults={"fingerprint": fingerprint, "quote": quote}
            )
            if fresh:
                row.order_id, row.paid = register_staff_sale(**sale)
                row.save(update_fields=["order_id", "paid"])
    except (DatabaseError, GatewayError, GatewayUnavailable) as error:
        row = sold_ticket(key, fingerprint)
        if row is None:
            if isinstance(error, DatabaseError):
                raise _error_from(error) from None
            raise
    if row.fingerprint != fingerprint:
        raise KeyReused
    return row.order_id, row.paid, row.quote
