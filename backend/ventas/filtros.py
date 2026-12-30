"""The price range and the order a visitor asks the catalogue for.

Both look at what the store charges today, offers included, and in cents: a whole number that
grows is what the cursor of the trays (`api.paginacion`) can stand on.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from django.db.models import BigIntegerField, Case, DecimalField, ExpressionWrapper, F, Value, When
from django.db.models.functions import Cast, Round

from inventory.models import Promotion
from ventas.numeros import ungroup

ORDERS = {"precio": "Más barato", "-precio": "Más caro", "nuevo": "Lo más nuevo"}
# Above every price in cents and every id: what counts down from here goes from high to low.
CEILING = 10**12
AMOUNT_MAX_LENGTH = 20


def price_today():
    """What each product costs today, in cents, by the rule the pages show (`price_for`)."""
    offers = [
        When(pk=offer.product_id, then=Value(offer.price_for(offer.product.price_per_kg)))
        for offer in Promotion.running().select_related("product")
    ]
    price = Case(
        *offers,
        default=F("price_per_kg"),
        output_field=DecimalField(max_digits=12, decimal_places=2),
    )
    return Cast(Round(price * 100), BigIntegerField())


def _from_the_top(field):
    counted = Value(CEILING, output_field=BigIntegerField()) - F(field)
    return ExpressionWrapper(counted, output_field=BigIntegerField())


def _cents(typed):
    """An amount of pesos as somebody types it, in cents, or None when it is not a price."""
    try:
        amount = Decimal(ungroup(typed[:AMOUNT_MAX_LENGTH]))
    except InvalidOperation:
        return None
    if not amount.is_finite() or not 0 <= amount <= CEILING // 100:
        return None
    return round(amount * 100)


def _pesos(cents):
    return "" if cents is None else f"{Decimal(cents) / 100:,.2f}".removesuffix(".00")


@dataclass(frozen=True)
class PriceFilter:
    low: int | None = None
    high: int | None = None
    order: str = ""

    @classmethod
    def from_address(cls, params):
        """What `precio_desde`, `precio_hasta` and `orden` ask for, without what makes no sense."""
        low, high = _cents(params.get("precio_desde", "")), _cents(params.get("precio_hasta", ""))
        if low is not None and high is not None and low > high:
            low, high = high, low
        order = params.get("orden", "")
        return cls(low, high, order if order in ORDERS else "")

    @property
    def has_range(self):
        return self.low is not None or self.high is not None

    def apply(self, products):
        """`products` between the two prices, both included, in the order asked for."""
        if self.has_range or self.order.endswith("precio"):
            products = products.annotate(price_cents=price_today())
        if self.has_range:
            high = CEILING if self.high is None else self.high
            products = products.filter(price_cents__range=(self.low or 0, high))
        if self.order == "precio":
            return products.order_by("price_cents", "name", "pk")
        if self.order == "-precio":
            products = products.annotate(price_down=_from_the_top("price_cents"))
            return products.order_by("price_down", "name", "pk")
        if self.order == "nuevo":
            return products.annotate(id_down=_from_the_top("pk")).order_by("id_down", "pk")
        return products

    @property
    def desde(self):
        return _pesos(self.low)

    @property
    def hasta(self):
        return _pesos(self.high)

    @property
    def orders(self):
        return [("", "A–Z"), *ORDERS.items()]

    @property
    def words(self):
        """The range as a sentence says it: «de $20 a $100»."""
        if self.low is not None and self.high is not None:
            return f"de ${self.desde} a ${self.hasta}"
        if self.low is not None:
            return f"desde ${self.desde}"
        return f"hasta ${self.hasta}" if self.high is not None else ""

    def address(self, *, with_range=True, **others):
        """The query string of an address that keeps this filter next to `others`."""
        asked = dict(others)
        if with_range:
            asked["precio_desde"] = self.desde.replace(",", "")
            asked["precio_hasta"] = self.hasta.replace(",", "")
        asked["orden"] = self.order
        return urlencode({name: value for name, value in asked.items() if value})
