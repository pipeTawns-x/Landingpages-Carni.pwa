"""The total of a cart, closed on the server, in the three ways to order (#3439 §5, T9 §2.1-2.3).

The cart total and the payment share one function: `quote_order` loads the active products and
their rows, closes every line with `inventory.pricing.close_price` and adds them up with
`order_total`, plus the zone fee or free shipping from an amount. Nothing the client sends enters
a total: a line carries only `product_id`, `mode` and the fields of its mode.

Lines (the JSON contract, docs/contratos/precios-y-envio.md §9):

- by weight: `{"mode": "weight", "weight": "1.5", "unit": "kg"}` (g, kg or lb; priced on the
  exact kilos with the factor of `quote_line`, 1 lb = 0.45359237 kg, and the weight shown to the
  gram) or `{"mode": "weight", "grams": 850}`;
- by price: `{"mode": "money", "amount": "260.00", "amount_currency": "USD"}`; the amount is read in
  `amount_currency` (MXN or USD; without it, in the currency of the order). Dollars become pesos
  at the panel's rate (`house_rate`) before the price is closed, so 10 USD is 10 x the rate in
  any cart, and pesos stay pesos in a dollar cart (Eduardo's rule 6). The dollar total is the
  peso total over the rate, half up (contract §2.2);
- by piece: `{"mode": "pieces", "quantity": 3}` for a product priced per piece (its standard
  weight comes from `product_cut_specs`), or with `size_id` / `piece_weight_kg` for a product
  priced per kilo.

What can be quoted but not paid (F-32: the minimum of Stripe and of the store, the maximum
of the store, the weight cap of a line of pieces) is listed in `blocking`; the payment refuses a
quote that is not `payable`.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.utils import timezone

from inventory import packages, pricing, sources
from inventory.models import Product, Promotion, StoreCutSpec
from inventory.pricing import CENT, ClosedPrice, PieceVariant, PricingError, StandardPiece
from ventas import catalog, domain, services, shipping
from ventas.models import DeliveryZone, ProductSize, ShopSettings, StoreSettings

CURRENCIES = ("MXN", "USD")
RATE_STEP = Decimal("0.0001")
DELIVERY_TYPES = ("pickup", "delivery")
GRAMS_PER_UNIT = {"g": Decimal(1), "kg": Decimal(1000), "lb": Decimal("453.59237")}
# Stripe refuses a charge below these (https://docs.stripe.com/currencies).
STRIPE_MINIMUM = {"MXN": Decimal("10.00"), "USD": Decimal("0.50")}
# A request body larger than this is refused with 413 before it is parsed.
MAX_BODY_BYTES = 32 * 1024

_WEIGHT_TEXT = re.compile(r"[0-9]{1,7}(\.[0-9]{1,4})?")
_MONEY_TEXT = re.compile(r"[0-9]{1,7}(\.[0-9]{1,2})?")


# A pieces line of a product priced per kilo, cut to a thickness, keeps it under this key until
# its weight is estimated (`_estimated_cut`).
THICKNESS = "thickness_in"
# The inches accepted on a side where the cut has no limit of its own (the slider of the product
# page offers the same); inside its own limits the database checks.
THICKNESS_RANGE = (Decimal("0.50"), Decimal("3.00"))


class QuoteRefused(Exception):
    """The cart cannot be totalled. `code` is a code of `domain.ERROR_MESSAGES`; `line` is the
    position of the line at fault, or None when the fault is the order itself."""

    def __init__(self, code: str, line: int | None = None, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.line = line
        self.detail = detail

    @property
    def message(self) -> str:
        return domain.message_for(self.code)


@dataclass(frozen=True)
class OrderQuote:
    currency: str
    lines: list[ClosedPrice]
    names: list[str]
    subtotal_mxn: Decimal
    delivery_type: str
    zone: DeliveryZone | None
    delivery_fee_mxn: Decimal | None
    free_shipping: bool
    free_shipping_from_mxn: Decimal | None
    total_mxn: Decimal
    total_usd: Decimal | None
    house_rate: Decimal | None
    blocking: list[str] = field(default_factory=list)

    @property
    def payable(self) -> bool:
        return not self.blocking

    @property
    def charge(self) -> tuple[Decimal, str]:
        """What the payment charges: the total in the currency of the order."""
        if self.currency == "USD":
            return self.total_usd, "USD"
        return self.total_mxn, "MXN"

    def as_json(self) -> dict[str, object]:
        """The answer of `POST /carrito/total/`: money and weights as text, never a float."""
        return {
            "currency": self.currency,
            "lines": [
                {**line.as_json(), "name": name}
                for line, name in zip(self.lines, self.names, strict=True)
            ],
            "subtotal_mxn": _money(self.subtotal_mxn),
            "delivery": {
                "type": self.delivery_type,
                "zone": None if self.zone is None else {"id": self.zone.id, "name": self.zone.name},
                "fee_mxn": _money(self.delivery_fee_mxn),
                "free_shipping": self.free_shipping,
                "free_shipping_from_mxn": _money(self.free_shipping_from_mxn),
            },
            "total_mxn": _money(self.total_mxn),
            "total_usd": _money(self.total_usd),
            "house_rate": None if self.house_rate is None else format(self.house_rate, "f"),
            "payable": self.payable,
            "blocking": list(self.blocking),
            "blocking_messages": [domain.message_for(code) for code in self.blocking],
        }


def _money(value: Decimal | None) -> str | None:
    return None if value is None else format(value.quantize(CENT, rounding=ROUND_HALF_UP), "f")


KG_PER_UNIT = {"g": Decimal("0.001"), "kg": Decimal(1), "lb": Decimal("0.45359237")}


def to_kg(weight: object, unit: object) -> Decimal:
    """A weight in g, kg or lb as exact kilos, with the factor of the store's `quote_line`
    (1 lb = 0.45359237 kg): the price is closed on these, never on a rounded weight."""
    if unit not in KG_PER_UNIT:
        raise PricingError("invalid_items", "a weight goes in g, kg or lb")
    if isinstance(weight, bool) or not isinstance(weight, int | str):
        raise PricingError("invalid_amount", "a weight is digits with a decimal point")
    if not _WEIGHT_TEXT.fullmatch(str(weight)):
        raise PricingError("invalid_amount", "a weight is digits with a decimal point")
    return Decimal(str(weight)) * KG_PER_UNIT[unit]


def to_grams(weight: object, unit: object) -> int:
    """A weight in g, kg or lb, in whole grams rounded half up (1 lb = 453.59237 g exactly)."""
    if unit not in GRAMS_PER_UNIT:
        raise PricingError("invalid_items", "a weight goes in g, kg or lb")
    if isinstance(weight, bool) or not isinstance(weight, int | str):
        raise PricingError("invalid_amount", "a weight is digits with a decimal point")
    if not _WEIGHT_TEXT.fullmatch(str(weight)):
        raise PricingError("invalid_amount", "a weight is digits with a decimal point")
    grams = (Decimal(str(weight)) * GRAMS_PER_UNIT[unit]).quantize(
        Decimal(1), rounding=ROUND_HALF_UP
    )
    return int(grams)


def _session_number(value: object) -> Decimal | None:
    """The number a session cart holds, or None when it is not one (a corrupt session row).

    The session keeps what the browser once typed, so a bad value must reach the quote as an
    `invalid_amount` of its own line and never break the page; it is also never quantized when it
    cannot be (`1e30` overflows the context).
    """
    try:
        number = Decimal(str(value))
        if number.is_finite():
            number.quantize(CENT)  # raises for what the cent grid cannot hold, like 1e30
    except InvalidOperation:
        return None
    return number


def from_session_line(line: Mapping) -> dict[str, object]:
    """A line of the store's session cart (`{product_id, mode, amount, unit, ...}`) in the shape
    of `close_price`. The session keeps what the customer typed, never a price."""
    mode = line.get("mode")
    amount = line.get("amount")
    base = {"product_id": line.get("product_id"), "mode": mode}
    if mode == "weight":
        return {**base, "weight": amount, "unit": line.get("unit")}
    if mode == "money":
        number = _session_number(amount)
        # A corrupt value stays text so `close_price` refuses it (invalid_amount) at its line.
        shown = str(amount) if number is None else format(number.quantize(CENT), "f")
        money = {**base, "amount": shown}
        if line.get("amount_currency") in CURRENCIES:
            money["amount_currency"] = line["amount_currency"]
        return money
    if mode == "pieces":
        # Never truncate: "2.5" pieces stays text, and `close_price` refuses it (invalid_amount).
        count = _session_number(amount)
        whole = count is not None and count.is_finite() and count == count.to_integral_value()
        pieces = {**base, "quantity": int(count) if whole else str(amount)}
        if line.get("thickness_in") not in (None, ""):
            pieces["thickness_in"] = str(line["thickness_in"])
        return pieces
    return base


def lines_in(lines, currency) -> list[dict[str, object]]:
    """The lines of the counter with each money amount in `currency`, the one of the order.

    What the cashier types is pesos, and `create_order_staff` reads a money amount in the currency
    of the order: in one charged in dollars, 1,500 pesos would be sold as 1,500 dollars. Raises
    `QuoteRefused("fx_unavailable")` when an amount has to change and there is no rate in force.
    """
    ready, rate = [], None
    for line in lines:
        typed_in = line.get("amount_currency") or domain.DEFAULT_CURRENCY
        line = {key: value for key, value in line.items() if key != "amount_currency"}
        if line["mode"] == "money" and typed_in != currency:
            rate = rate or _house_rate(services.get_gateway())
            change = usd_total if currency == "USD" else sources.mxn_for_usd
            line["amount"] = format(change(Decimal(line["amount"]), rate), "f")
        ready.append(line)
    return ready


def _pricing_line(raw: object) -> dict[str, object]:
    """Check the client's fields and turn a weight with its unit into whole grams."""
    if not isinstance(raw, Mapping):
        raise PricingError("invalid_items", "a line is an object")
    line = dict(raw)
    product_id = line.get("product_id")
    if isinstance(product_id, bool) or not isinstance(product_id, int):
        raise PricingError("invalid_items", "product_id is the id of a product")
    thickness = line.pop("thickness_in", None)
    if thickness is not None:
        if line.get("mode") != "pieces" or not _WEIGHT_TEXT.fullmatch(str(thickness)):
            raise PricingError("invalid_items", "a thickness in inches, for pieces only")
        line[THICKNESS] = str(thickness)
    amount_currency = line.pop("amount_currency", None)
    if amount_currency is not None:
        if line.get("mode") != "money" or amount_currency not in CURRENCIES:
            raise PricingError("invalid_items", "amount_currency is MXN or USD, for money only")
        line["amount_currency"] = amount_currency
    unit = line.pop("unit", None)
    weight = line.pop("weight", None)
    if line.get("mode") == "weight":
        if weight is not None and "grams" in line:
            raise PricingError("invalid_items", "a weight or grams, not both")
        if weight is not None:
            line["kg"] = to_kg(weight, unit)
        elif unit not in (None, "g"):
            raise PricingError("invalid_items", "grams are already grams")
    elif unit is not None or weight is not None:
        raise PricingError("invalid_items", "a unit only goes with a weight")
    return line


def _check_items(items: object) -> list:
    if not isinstance(items, Sequence) or isinstance(items, str | bytes) or not items:
        raise QuoteRefused("invalid_items", detail="the cart has no lines")
    if len(items) > pricing.MAX_ORDER_LINES:
        raise QuoteRefused("too_many_lines")
    return list(items)


def _promotion_prices(products, now) -> dict[int, Decimal]:
    promotions = (
        Promotion.running(now).filter(product_id__in=[p.id for p in products]).order_by("starts_at")
    )
    by_product = {p.id: p for p in products}
    return {
        promo.product_id: promo.price_for(by_product[promo.product_id].price_per_kg)
        for promo in promotions
    }


def _standard_pieces(products) -> dict[int, StandardPiece]:
    pieces = {}
    for spec in StoreCutSpec.objects.filter(product_id__in=[p.id for p in products]):
        weight = spec.avg_piece_weight_kg
        if weight is not None and weight > 0:
            tolerance = spec.piece_tolerance_kg or Decimal("0")
            pieces[spec.product_id] = StandardPiece(weight_kg=weight, tolerance_kg=tolerance)
    return pieces


def _whole_pieces(gateway, lines) -> dict[int, list[PieceVariant]]:
    if not any("piece_weight_kg" in line for line in lines):
        return {}
    variants: dict[int, list[PieceVariant]] = {}
    for lot in gateway.open_lots():
        variants.setdefault(lot["product_id"], []).append(
            PieceVariant(piece_weight_kg=lot["piece_weight_kg"], pieces_left=lot["pieces_left"])
        )
    return variants


def house_rate_or_none(gateway=None) -> Decimal | None:
    """The panel's house rate when it is fresh, else None (to show dollars beside pesos)."""
    try:
        return _house_rate(gateway or services.get_gateway())
    except QuoteRefused:
        return None


def _house_rate(gateway) -> Decimal:
    fx = gateway.current_fx()
    if fx.get("status") != "ok" or fx.get("house_rate") is None:
        raise QuoteRefused("fx_unavailable")
    # orders.fx_rate_used is numeric(12,4): the quote, the attempt and the order use one rate.
    try:
        rate = Decimal(str(fx["house_rate"])).quantize(RATE_STEP, rounding=ROUND_HALF_UP)
    except InvalidOperation as error:
        raise QuoteRefused("fx_unavailable") from error
    if not rate.is_finite() or rate <= 0:
        raise QuoteRefused("fx_unavailable")
    return rate


def _delivery(delivery_type, zone_id, subtotal, settings):
    """The zone and its fee, or free shipping from the threshold. Pickup costs nothing."""
    if delivery_type not in DELIVERY_TYPES:
        raise QuoteRefused("invalid_delivery_type")
    if delivery_type == "pickup":
        return None, None, False
    if isinstance(zone_id, bool) or not isinstance(zone_id, int):
        raise QuoteRefused("out_of_range", detail="choose a delivery zone")
    zone = DeliveryZone.objects.filter(pk=zone_id, is_active=True).first()
    if zone is None or not shipping.is_usable(zone):
        raise QuoteRefused("out_of_range", detail="that zone is not offered")
    threshold = settings.free_shipping_from_mxn
    if threshold is not None and subtotal >= threshold:
        return zone, Decimal("0.00"), True
    return zone, zone.fee.quantize(CENT, rounding=ROUND_HALF_UP), False


def _blocking(lines, subtotal, total_mxn, total_usd, currency, delivery_type, settings):
    """What may be quoted but not paid (F-32). Stock is not on the list (Eduardo's rule 2: a sale
    is never refused for stock; the paid order is flagged second batch instead).

    The store minimum is the rule of every order (`_create_order`, 20261113000002): the row of
    `store_settings` for the delivery type, against the lines without the shipping. The Stripe
    minimum is a separate floor on the charge itself.
    """
    codes = []
    store_min = StoreSettings.current().minimum_for(delivery_type)
    below_stripe = (
        total_usd < STRIPE_MINIMUM["USD"]
        if currency == "USD"
        else total_mxn < STRIPE_MINIMUM["MXN"]
    )
    if below_stripe or subtotal < store_min:
        codes.append("below_minimum_order")
    if settings.order_max_mxn is not None and total_mxn > settings.order_max_mxn:
        codes.append("above_maximum_order")
    cap = settings.max_line_weight_kg
    if cap is not None and any(line.mode == "pieces" and line.weight_kg > cap for line in lines):
        codes.append("line_too_heavy")
    return codes


def quote_order(
    items,
    *,
    currency: str = "MXN",
    delivery_type: str = "pickup",
    zone_id: object = None,
    gateway=None,
    now=None,
) -> OrderQuote:
    """Close every line and add up the order. Raises `QuoteRefused` with the code and the line.

    The number of lines is checked before any query (F-32); only active products of active
    categories are sold (L22); a size or a whole piece must be one of THAT product's.
    """
    items = _check_items(items)
    if currency not in CURRENCIES:
        raise QuoteRefused("invalid_currency")
    lines = []
    for index, raw in enumerate(items):
        try:
            lines.append(_pricing_line(raw))
        except PricingError as error:
            raise QuoteRefused(error.code, index, error.detail) from None

    gateway = gateway or services.get_gateway()
    now = now or timezone.now()
    ids = {line["product_id"] for line in lines}
    products = {p.id: p for p in catalog.active_products().filter(pk__in=ids)}
    for index, line in enumerate(lines):
        if line["product_id"] not in products:
            raise QuoteRefused("product_not_found", index)
    for line in lines:
        if line.get("mode") == "money":
            line.setdefault("amount_currency", currency)
    needs_rate = currency == "USD" or any(line.get("amount_currency") == "USD" for line in lines)
    house_rate = _house_rate(gateway) if needs_rate else None
    promo_prices = _promotion_prices(list(products.values()), now)
    standard = _standard_pieces(list(products.values()))
    whole = _whole_pieces(gateway, lines)
    sizes = list(ProductSize.objects.filter(product_id__in=ids, is_active=True))

    closed, names = [], []
    for index, line in enumerate(lines):
        product = products[line["product_id"]]
        line = dict(line)
        amount_currency = line.pop("amount_currency", None)
        if _is_estimated_cut(product, line):
            closed.append(_estimated_cut(gateway, product, line, index))
            names.append(product.name)
            continue
        try:
            if amount_currency == "USD":
                pesos = sources.mxn_for_usd(_usd_amount(line.get("amount")), house_rate)
                line = {**line, "amount": format(pesos, "f")}
            price = pricing.close_price(
                product,
                line,
                sizes=sizes,
                whole_pieces=whole.get(product.id, ()),
                price_per_kg=promo_prices.get(product.id),
                standard_piece=standard.get(product.id),
            )
            closed.append(_warned_by_its_cuts(product, price))
        except (PricingError, sources.InventoryError) as error:
            raise QuoteRefused(error.code, index, error.detail) from None
        names.append(product.name)

    subtotal = sum((line.total for line in closed), Decimal("0")).quantize(CENT)
    settings = ShopSettings.current()
    zone, fee, free = _delivery(delivery_type, zone_id, subtotal, settings)
    try:
        total_mxn = pricing.order_total(closed, fee)
    except PricingError as error:
        raise QuoteRefused(error.code, detail=error.detail) from None
    total_usd = None
    if currency == "USD":
        total_usd = usd_total(total_mxn, house_rate)
    return OrderQuote(
        currency=currency,
        lines=closed,
        names=names,
        subtotal_mxn=subtotal,
        delivery_type=delivery_type,
        zone=zone,
        delivery_fee_mxn=fee,
        free_shipping=free,
        free_shipping_from_mxn=settings.free_shipping_from_mxn,
        total_mxn=total_mxn,
        total_usd=total_usd,
        house_rate=house_rate,
        blocking=_blocking(
            closed, subtotal, total_mxn, total_usd, currency, delivery_type, settings
        ),
    )


def _warned_by_its_cuts(product, price: ClosedPrice) -> ClosedPrice:
    """A package has no stock of its own (always 0), so the rule of a piece would call it short
    every time. What its cuts allow decides instead; when none is counted there is no warning."""
    supply = packages.supply(product)
    if supply is None:
        return price
    short = supply.units is not None and price.quantity > supply.units
    return replace(price, warnings=["low_stock"] if short else [])


def _is_estimated_cut(product, line) -> bool:
    """Pieces of a product priced per kilo that name neither a size nor a whole piece: their
    weight is the store's estimate for the cut (average piece, scaled by the thickness)."""
    return (
        line.get("mode") == "pieces"
        and product.price_unit == "kg"
        and not {"size_id", "piece_weight_kg"} & set(line)
    )


def _estimated_cut(gateway, product, line, index) -> ClosedPrice:
    """Close a pieces line with the estimate the store already makes (`quote_line`, the average
    piece weight times thickness over the default thickness, or the piece lots). It is reused,
    not re-implemented: one estimate in the database, read here into the one quote."""
    quantity = line.get("quantity")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
        raise QuoteRefused("invalid_amount", index, "pieces must be a whole number")
    if line.get(THICKNESS) is not None and _outside_default_range(product, line[THICKNESS]):
        raise QuoteRefused("invalid_amount", index, "the thickness is outside the range")
    store_line = {
        "product_id": product.id,
        "mode": "pieces",
        "amount": str(quantity),
        "unit": None,
        "thickness_in": line.get(THICKNESS),
        "note": None,
    }
    try:
        quoted = gateway.quote_cart([store_line], "MXN").lines[0]
    except services.GatewayError as error:
        raise QuoteRefused(error.code, index) from None
    return ClosedPrice(
        product_id=product.id,
        mode="pieces",
        source="estimated_cut",
        size_id=None,
        quantity=quantity,
        unit_price=None,
        price_per_kg=quoted.unit_price,
        weight_kg=quoted.quantity_kg,
        total=quoted.line_total_mxn,
        warnings=list(quoted.warnings),
    )


def _outside_default_range(product, thickness: str) -> bool:
    """A thin enough number would lower the estimate to almost nothing."""
    spec = StoreCutSpec.objects.filter(product_id=product.id).first()
    inches = Decimal(thickness)
    low, high = THICKNESS_RANGE
    return (getattr(spec, "thickness_min_in", None) is None and inches < low) or (
        getattr(spec, "thickness_max_in", None) is None and inches > high
    )


def as_store_quote(quote: "OrderQuote") -> services.Quote:
    """The one quote in the shape the cart and counter pages already draw (`services.Quote`)."""
    rate = quote.house_rate
    lines = []
    list_prices = dict(
        Product.objects.filter(pk__in={line.product_id for line in quote.lines}).values_list(
            "pk", "price_per_kg"
        )
    )
    fixed_size_ids = set(
        ProductSize.objects.filter(
            pk__in={line.size_id for line in quote.lines if line.size_id is not None},
            fixed_price__isnull=False,
        ).values_list("pk", flat=True)
    )
    for line in quote.lines:
        pieces = line.mode == "pieces"
        lines_discount = _discount(line, list_prices, fixed_size_ids)
        lines.append(
            services.QuoteLine(
                product_id=line.product_id,
                sale_mode=line.mode,
                quantity_kg=line.weight_kg,
                pieces=line.quantity if pieces else None,
                unit_price=line.unit_price if line.unit_price is not None else line.price_per_kg,
                line_total_mxn=line.total,
                discount_mxn=lines_discount,
                line_total_usd=None if rate is None else usd_total(line.total, rate),
                warnings=list(line.warnings),
            )
        )
    return services.Quote(
        lines=lines,
        total_mxn=quote.total_mxn,
        total_usd=quote.total_usd
        if quote.total_usd is not None
        else (None if rate is None else usd_total(quote.total_mxn, rate)),
        currency=quote.currency,
        fx=None if rate is None else {"house_rate": format(rate, "f")},
    )


def _discount(line: ClosedPrice, list_prices: Mapping, fixed_size_ids: set) -> Decimal:
    """What a promotion took off a line priced per kilo: (list - promotion) x its weight.

    `list_prices` maps a product id to its list price per kilo and `fixed_size_ids` holds the ids
    of the sizes with a fixed price; `as_store_quote` reads both once for the whole quote.
    """
    if line.source in ("fixed_piece", "estimated_cut"):
        return Decimal("0.00")
    if line.source == "standard_size" and line.size_id in fixed_size_ids:
        # The owner's price for the piece ignores the price per kilo, so a promotion on the kilo
        # takes nothing off it.
        return Decimal("0.00")
    price = list_prices.get(line.product_id)
    if price is None or price <= line.price_per_kg:
        return Decimal("0.00")
    return ((price - line.price_per_kg) * line.weight_kg).quantize(CENT)


def _usd_amount(value: object) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, int | str):
        raise PricingError("invalid_amount", "an amount in dollars and cents")
    if not _MONEY_TEXT.fullmatch(str(value)):
        raise PricingError("invalid_amount", "an amount in dollars and cents")
    return Decimal(str(value)).quantize(CENT)


def usd_total(total_mxn, house_rate) -> Decimal:
    """The charge in dollars: the peso total over the rate, to the cent, half up (contract §2.2,
    and what `open_checkout_attempt` stores, so the quote and the charge never differ)."""
    return (total_mxn / house_rate).quantize(CENT, rounding=ROUND_HALF_UP)
