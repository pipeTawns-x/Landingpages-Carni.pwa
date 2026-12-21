"""«¿Qué cortes se venden más?»: the sales chart of the panel (/panel/ventas/grafica/).

One address, two answers. An Ajax GET (the header `X-Requested-With: XMLHttpRequest`) gets JSON:
the sales added up per cut over the last 7 or 30 days, the totals of that window and the sales of
each of its days. Any other GET gets the page, which holds the place of the React island that
draws the cards from that JSON and the same numbers in a table, so it still works without
JavaScript.

What counts is what `panel.metrics.weekly_sales` counts, so the two charts of the panel agree:
every order that is not cancelled, on the local day of the store (America/Mexico_City). The lines
of an order are the `lines` of the `panel_orders` view (a JSON list that Postgres builds), so the
sum is made here, with Decimal, over the rows of the window only. Every total the cards show is
added up here: the island formats the numbers and does no sums of money.

The answer holds aggregates and nothing else: no name, phone, address, note or order id.
"""

import datetime
import logging
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.vary import vary_on_headers

from inventory.models import Product
from panel import metrics as panel_metrics
from panel.access import panel_admin_required
from ventas.models import PanelOrder
from ventas.templatetags import vite

logger = logging.getLogger("ventas.grafica")

# The two periods the chart offers, and the one it opens with.
DAYS_ALLOWED = ("7", "30")
DEFAULT_DAYS = 7
# The Vite entry that mounts the island of the cards, an input of vite.django.config.js.
CHART_ENTRY = "src/entry/grafica-ventas.tsx"
TEMPLATE = "ventas/grafica_ventas.html"
KILOS_STEP = Decimal("0.001")
MONEY_STEP = Decimal("0.01")
SHARE_STEP = Decimal("0.1")
BAD_DAYS = "El periodo debe ser de 7 o 30 días."
UNAVAILABLE = "No se pudieron cargar las ventas. Inténtalo de nuevo en un momento."


def is_ajax(request):
    """Whether the caller wants data: `request.is_ajax()` is gone, the header is the test."""
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def parse_days(raw):
    """The period asked for: the default when the query has none, None when it is not 7 or 30.

    Only the exact texts "7" and "30" pass: "07", "7.0", " 7" and "" are refused, so a client
    that sends something else finds out instead of being answered a period it did not ask for.
    """
    if raw is None:
        return DEFAULT_DAYS
    return int(raw) if raw in DAYS_ALLOWED else None


def _decimal(value):
    """The number a text of a line holds, or None when it is missing, malformed or not finite."""
    try:
        number = Decimal(str(value))
    except ArithmeticError:
        return None
    return number if number.is_finite() else None


def _text(value, step):
    """A Decimal as text rounded half up to `step`: "860.00" for money, "4.300" for kilos."""
    return format(value.quantize(step, rounding=ROUND_HALF_UP), "f")


def _empty_total():
    """What is added up for a product, a day or a window: kilos, pieces, revenue and its orders."""
    return {"kilos": Decimal(0), "pieces": 0, "revenue": Decimal(0), "orders": set()}


def _add(total, order_id, kilos, pieces, subtotal):
    """Add one line of an order to a total; the order is kept in a set so it counts once."""
    total["kilos"] += kilos
    total["pieces"] += pieces
    total["revenue"] += subtotal
    total["orders"].add(order_id)


def _fold(totals, by_kilo):
    """Several per-product totals as one: kilos only from products sold by the kilo, pieces only
    from the others. A product that is not in `by_kilo` (it no longer exists) adds nothing, so a
    window adds up to exactly the cuts that are listed."""
    folded = _empty_total()
    for product_id, total in totals.items():
        if product_id not in by_kilo:
            continue
        if by_kilo[product_id]:
            folded["kilos"] += total["kilos"]
        else:
            folded["pieces"] += total["pieces"]
        folded["revenue"] += total["revenue"]
        folded["orders"] |= total["orders"]
    return folded


def _public(total):
    """The numbers of a total the way the JSON writes them: text for money and kilos."""
    return {
        "kilos": _text(total["kilos"], KILOS_STEP),
        "piezas": total["pieces"],
        "ingresos_mxn": _text(total["revenue"], MONEY_STEP),
        "pedidos": len(total["orders"]),
    }


def _share(part, whole):
    """`part` as a percentage of `whole`, as text with one decimal; None when there is no whole."""
    if not whole:
        return None
    return _text(Decimal(part) * 100 / Decimal(whole), SHARE_STEP)


def sales_by_cut(today, days):
    """The sales of the `days` local days that end on `today`: per cut, in total and per day.

    A cut is a product. Its kilos are only those of a product sold by the kilo, and its pieces
    only those of a product sold by the piece or the package (`price_unit`); the other number is
    None. Revenue is the sum of the subtotals of its lines, which are in MXN and leave out the
    delivery fee and any refund (a refund is not tied to a cut, so none is shared out). `pedidos`
    counts each order once, however many lines it has of the cut. The cuts come best seller
    (by revenue) first, and each carries the id of its product, because a name is not unique, and
    its `participacion`: the percentage it is of the kilos, the pieces, the revenue and the orders
    of the window, None for the kilos or the pieces it has none of.

    `totales` adds up the same lines as the cuts, so the cards, the table and the sum of the days
    cannot disagree; its `pedidos` counts each order once even when it has several cuts, so it is
    not the sum of the column. `serie` has one row per local day of the window, oldest first, with
    zeros for a day without sales: the sparklines of the cards draw it. The numbers of a day are
    the numbers of a window of one day.

    Two queries, however many orders there are: the orders of the window, and the products in them.
    The window comes back as dates (`desde` and `hasta`, both included); JSON writes them as ISO.
    """
    first_day = today - datetime.timedelta(days=days - 1)
    # The same local day as `weekly_sales` takes: the window opens at 00:00:00 of the first day and
    # closes at 00:00:00 of the day after `today`.
    opens = panel_metrics._start_of_local_day(first_day)
    closes = panel_metrics._start_of_local_day(today + datetime.timedelta(days=1))
    orders = (
        PanelOrder.objects.exclude(status="cancelled")
        .filter(created_at__gte=opens, created_at__lt=closes)
        .values_list("order_id", "created_at", "lines")
    )

    sums = {}
    day_sums = {}
    for order_id, created_at, lines in orders:
        day = timezone.localtime(created_at).date()
        for entry in lines if isinstance(lines, list) else []:
            if not isinstance(entry, dict):
                continue
            subtotal = _decimal(entry.get("subtotal"))
            product_id = entry.get("product_id")
            if subtotal is None or not isinstance(product_id, int):
                continue
            kilos = _decimal(entry.get("quantity_kg")) or Decimal(0)
            pieces = entry.get("pieces")
            pieces = pieces if isinstance(pieces, int) and pieces > 0 else 0
            for total in (
                sums.setdefault(product_id, _empty_total()),
                day_sums.setdefault(day, {}).setdefault(product_id, _empty_total()),
            ):
                _add(total, order_id, kilos, pieces, subtotal)

    products = Product.objects.filter(pk__in=list(sums)).values_list("pk", "name", "price_unit")
    names = {}
    by_kilo = {}
    for product_id, name, price_unit in products:
        names[product_id] = name
        by_kilo[product_id] = price_unit == Product.PriceUnit.KG

    window = _fold(sums, by_kilo)
    cuts = []
    for product_id, name in names.items():
        total = sums[product_id]
        kilo_cut = by_kilo[product_id]
        cuts.append(
            (
                total["revenue"],
                name,
                {
                    "id": product_id,
                    "nombre": name,
                    "kilos": _text(total["kilos"], KILOS_STEP) if kilo_cut else None,
                    "piezas": None if kilo_cut else total["pieces"],
                    "ingresos_mxn": _text(total["revenue"], MONEY_STEP),
                    "pedidos": len(total["orders"]),
                    "participacion": {
                        "kilos": _share(total["kilos"], window["kilos"]) if kilo_cut else None,
                        "piezas": None if kilo_cut else _share(total["pieces"], window["pieces"]),
                        "ingresos": _share(total["revenue"], window["revenue"]),
                        "pedidos": _share(len(total["orders"]), len(window["orders"])),
                    },
                },
            )
        )
    cuts.sort(key=lambda cut: (-cut[0], cut[1].casefold()))

    series = []
    for offset in range(days):
        day = first_day + datetime.timedelta(days=offset)
        series.append({"fecha": day, **_public(_fold(day_sums.get(day, {}), by_kilo))})
    return {
        "dias": days,
        "desde": first_day,
        "hasta": today,
        "cortes": [cut[2] for cut in cuts],
        "totales": _public(window),
        "serie": series,
    }


def chart_assets():
    """The tags that load the island script, or "" while the Vite build does not have the entry.

    The page is whole without the script: the table carries every number. So a build that has not
    been made yet (`npm run build:django`) leaves the table and logs it, and does not turn the
    whole page into a 500.
    """
    try:
        return vite.vite_asset(CHART_ENTRY)
    except ImproperlyConfigured:
        logger.warning("The Vite build has no %s: the sales page shows its table only", CHART_ENTRY)
        return ""


@method_decorator(panel_admin_required, name="dispatch")
class VentasPorCorteView(View):
    """The sales per cut over the last 7 or 30 days, as JSON for Ajax and as a page otherwise.

    The guard wraps `dispatch`, so a visitor without a panel session is sent to the access bridge
    whatever the method, and only then does the check of the method (GET and HEAD) run.

    A period that is not 7 or 30 is a 400 for a caller of the JSON, who sent a request that is
    wrong, and falls back to 7 days on the page, where a person edited the address by hand and
    is told so.
    """

    http_method_names = ["get", "head"]

    @method_decorator(vary_on_headers("X-Requested-With"))
    def get(self, request):
        days = parse_days(request.GET.get("dias"))
        if is_ajax(request):
            return self.answer_ajax(days)
        return self.answer_page(request, days)

    def answer_ajax(self, days):
        if days is None:
            return JsonResponse({"error": BAD_DAYS}, status=400)
        try:
            payload = sales_by_cut(timezone.localdate(), days)
        except DatabaseError:
            logger.exception("The sales per cut could not be read")
            return JsonResponse({"error": UNAVAILABLE}, status=503)
        return JsonResponse(payload)

    def answer_page(self, request, days):
        context = {
            "dias": days or DEFAULT_DAYS,
            "periodos": [int(option) for option in DAYS_ALLOWED],
            "aviso": BAD_DAYS if days is None else "",
        }
        try:
            context.update(sales_by_cut(timezone.localdate(), context["dias"]))
        except DatabaseError:
            logger.exception("The sales per cut could not be read")
            context["error"] = UNAVAILABLE
        else:
            context["chart_assets"] = chart_assets()
        return render(request, TEMPLATE, context)
