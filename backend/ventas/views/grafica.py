"""«¿Qué cortes se venden más?»: the sales chart of the panel (/panel/ventas/grafica/).

One address, two answers. An Ajax GET (the header `X-Requested-With: XMLHttpRequest`) gets JSON:
the sales added up per cut in one of the six timeframes of `ventas.temporalidades` (by the hour, the
day, the week, the month, the half-year or the year), the totals of that window, the sales of each
of its bars and of each channel, how much it moved against the one before, and how the store was
used (`ventas.activity`). `?por=` picks the timeframe and `?hasta=` a day of the past to end on. Any
other GET gets the page, which holds the place of the React island that draws the board from that
JSON and the same numbers in a table, so it still works without JavaScript. The home of the panel
mounts the same island over the same address.

What counts is a sale (`domain.SALE_STATUSES`: a paid order that was not cancelled), on the local
day of the store (America/Mexico_City), the same as on the orders board. The lines
of an order are the `lines` of the `panel_orders` view (a JSON list that Postgres builds), so the
sum is made here, with Decimal, over the rows of the window only. Every total the cards show is
added up here: the island formats the numbers and does no sums of money.

The answer holds aggregates and nothing else: no name, phone, address, note or order id.
"""

import datetime
import logging
import re
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.vary import vary_on_headers

from inventory.models import Product
from panel.access import panel_admin_required
from ventas import activity, domain, negocio, temporalidades
from ventas.models import PanelOrder
from ventas.templatetags import vite

logger = logging.getLogger("ventas.grafica")

# The board goes back no further than this: the store did not sell online before.
FIRST_YEAR = 2000
ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
# The Vite entry that mounts the island of the cards, an input of vite.django.config.js.
CHART_ENTRY = "src/entry/grafica-ventas.tsx"
TEMPLATE = "ventas/grafica_ventas.html"
KILOS_STEP = Decimal("0.001")
MONEY_STEP = Decimal("0.01")
SHARE_STEP = Decimal("0.1")
WHOLE_STEP = Decimal("1")
UNKNOWN_CHANNEL = "Otro canal"
# How the board says what a product is counted in.
UNITS = {
    Product.PriceUnit.KG: "kg",
    Product.PriceUnit.PIECE: "pieza",
    Product.PriceUnit.PACKAGE: "paquete",
}
BAD_FRAME = "Elige hora, día, semana, mes, 6 meses o año."
BAD_DAY = "Esa fecha no existe."
UNAVAILABLE = "No se pudieron cargar las ventas. Inténtalo de nuevo en un momento."


def is_ajax(request):
    """Whether the caller wants data: `request.is_ajax()` is gone, the header is the test."""
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def parse_frame(raw):
    """The timeframe asked for: the default when the query has none, None when it is not offered.

    Only the exact names pass, so a client that sends something else finds out instead of being
    answered a board it did not ask for.
    """
    if raw is None:
        return temporalidades.DEFAULT
    return raw if raw in temporalidades.FRAMES else None


def parse_day(raw):
    """The day the board ends on, written as «2026-12-22»; None when that is not a day."""
    if not ISO_DAY.fullmatch(raw):
        return None
    try:
        day = datetime.date.fromisoformat(raw)
    except ValueError:
        return None
    return day if day.year >= FIRST_YEAR else None


def asked_window(query):
    """The window a query asks for and, when it asks for something else, why: one of the two."""
    frame = parse_frame(query.get("por"))
    if frame is None:
        return None, BAD_FRAME
    until = query.get("hasta")
    if until is not None:
        until = parse_day(until)
        if until is None:
            return None, BAD_DAY
    return temporalidades.window(frame, until), ""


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


def _measures(total):
    """The four things the board measures, as numbers: what its shares and changes are made of."""
    return {
        "kilos": total["kilos"],
        "piezas": total["pieces"],
        "ingresos": total["revenue"],
        "pedidos": len(total["orders"]),
    }


def _change(now, before):
    """How much `now` moved against `before`, as a whole percentage in text ("12", "-8").

    None when there was nothing before: a sale after no sales is not a percentage of anything.
    """
    if not before:
        return None
    moved = (Decimal(now) - Decimal(before)) * 100 / Decimal(before)
    # Adding zero drops the sign of a "-0".
    return format(moved.quantize(WHOLE_STEP, rounding=ROUND_HALF_UP) + 0, "f")


def _channels(channel_sums, by_kilo, window):
    """The sales of each channel, the one with the most revenue first, with its share."""
    whole = _measures(window)
    rows = []
    for channel, totals in channel_sums.items():
        total = _fold(totals, by_kilo)
        if not total["orders"]:
            continue
        shares = {name: _share(part, whole[name]) for name, part in _measures(total).items()}
        name = domain.CHANNEL_LABELS.get(channel, UNKNOWN_CHANNEL)
        rows.append(
            (
                total["revenue"],
                name,
                {"canal": channel, "nombre": name, **_public(total), "participacion": shares},
            )
        )
    rows.sort(key=lambda row: (-row[0], row[1]))
    return [row[2] for row in rows]


def _bars_to_show(window, bar_sums):
    """Which bars the board draws, and which of them is still running.

    All of them, except in the hours of a day: those go from opening to closing time, and further
    when something was sold outside them or when the store is already past them.
    """
    places = range(len(window.starts))
    now = len(places) - 1 if window.running else None
    if window.frame == "hora":
        store = negocio.schedule()
        now = timezone.localtime().hour if window.running else None
        # A store that closes at 17:30 still sells in the hour of 17.
        last_open = store.closes.hour if store.closes.minute else store.closes.hour - 1
        used = [store.opens.hour, last_open, *bar_sums, *([now] if window.running else [])]
        places = range(min(used), max(used) + 1)
    return places, None if now is None else places.index(now)


def sales_by_cut(today, days):
    """The sales of the `days` local days that end on `today`, a bar for each: see `sales_in`."""
    return sales_in(temporalidades.of_days(today, days))


def sales_in(window):
    """The sales of a window of `ventas.temporalidades`: per cut, in total and per bar.

    A cut is a product. Its kilos are only those of a product sold by the kilo, and its pieces
    only those of a product sold by the piece or the package (`price_unit`); the other number is
    None. Revenue is the sum of the subtotals of its lines, which are in MXN and leave out the
    delivery fee and any refund (a refund is not tied to a cut, so none is shared out). `pedidos`
    counts each order once, however many lines it has of the cut. The cuts come best seller
    (by revenue) first, and each carries the id of its product, because a name is not unique, its
    picture (`foto`, "" without one), its page in the panel (`url`), what it is counted in
    (`unidad`) and its `participacion`: the
    percentage it is of the kilos, the pieces, the revenue and the orders of the window, None for
    the kilos or the pieces it has none of.

    `totales` adds up the same lines as the cuts, so the cards, the table and the sum of the bars
    cannot disagree; its `pedidos` counts each order once even when it has several cuts, so it is
    not the sum of the column. `serie` has one row per bar of the board, oldest first, with its
    first day (`fecha`), its hour when it is one (`hora`) and zeros without sales; `en_curso` is
    the place of the one that is still running, None in a window of the past. `canales` splits the
    window by where the order came from, `compra_promedio_mxn` is the revenue over the orders, and
    `horas`, `clientes`, `entregas` and `reembolsos` say how the store was used, over the same
    orders.

    `anterior` holds the totals of what the window is measured against (`window.before`), counted
    the same way, and `cambio` how much each measure moved against it: the whole window or, in
    halves and years, its last bar.

    Four queries, however many orders there are: the orders of both windows, their products, who
    had bought before and the refunds.
    The window comes back as dates (`desde` and `hasta`, both included); JSON writes them as ISO.
    """
    since, until = window.before
    # The days are the local ones of the store: a window opens at 00:00:00 of its first day and
    # closes at 00:00:00 of the day after its last.
    orders = PanelOrder.objects.filter(
        status__in=domain.SALE_STATUSES,
        created_at__gte=min(since, window.opens),
        created_at__lt=window.closes,
    ).values_list("order_id", "created_at", "channel", "lines", "delivery_type", "customer_phone")

    sums = {}
    sums_before = {}
    bar_sums = {}
    channel_sums = {}
    visits = {}
    for order_id, created_at, channel, lines, delivery_type, phone in orders:
        groups = [sums_before] if since <= created_at < until else []
        if created_at >= window.opens:
            bar = window.bar_of(created_at)
            groups += [sums, bar_sums.setdefault(bar, {}), channel_sums.setdefault(channel, {})]
            visits[order_id] = (timezone.localtime(created_at), channel, delivery_type, phone)
        for entry in lines if groups and isinstance(lines, list) else []:
            if not isinstance(entry, dict):
                continue
            subtotal = _decimal(entry.get("subtotal"))
            product_id = entry.get("product_id")
            if subtotal is None or not isinstance(product_id, int):
                continue
            kilos = _decimal(entry.get("quantity_kg")) or Decimal(0)
            pieces = entry.get("pieces")
            pieces = pieces if isinstance(pieces, int) and pieces > 0 else 0
            for group in groups:
                total = group.setdefault(product_id, _empty_total())
                _add(total, order_id, kilos, pieces, subtotal)

    products = Product.objects.filter(pk__in={*sums, *sums_before}).only(
        "pk", "name", "price_unit", "image_url"
    )
    by_kilo = {product.pk: product.price_unit == Product.PriceUnit.KG for product in products}

    whole = _fold(sums, by_kilo)
    cuts = []
    for product in products:
        if product.pk not in sums:
            continue
        total = sums[product.pk]
        kilo_cut = by_kilo[product.pk]
        cuts.append(
            (
                total["revenue"],
                product.name,
                {
                    "id": product.pk,
                    "nombre": product.name,
                    "foto": product.image_src,
                    "url": reverse("inventory:detail", args=[product.pk]),
                    "unidad": UNITS.get(product.price_unit, "pieza"),
                    "kilos": _text(total["kilos"], KILOS_STEP) if kilo_cut else None,
                    "piezas": None if kilo_cut else total["pieces"],
                    "ingresos_mxn": _text(total["revenue"], MONEY_STEP),
                    "pedidos": len(total["orders"]),
                    "participacion": {
                        "kilos": _share(total["kilos"], whole["kilos"]) if kilo_cut else None,
                        "piezas": None if kilo_cut else _share(total["pieces"], whole["pieces"]),
                        "ingresos": _share(total["revenue"], whole["revenue"]),
                        "pedidos": _share(len(total["orders"]), len(whole["orders"])),
                    },
                },
            )
        )
    cuts.sort(key=lambda cut: (-cut[0], cut[1].casefold()))

    places, running = _bars_to_show(window, bar_sums)
    bars = {place: _fold(bar_sums.get(place, {}), by_kilo) for place in places}
    series = []
    for place in places:
        start = timezone.localtime(window.starts[place])
        hour = start.hour if window.frame == "hora" else None
        series.append({"fecha": start.date(), "hora": hour, **_public(bars[place])})

    before = _fold(sums_before, by_kilo)
    # Only the orders the totals count: one without a line that can be read is in neither.
    counted = [visits[order_id] for order_id in whole["orders"]]
    refunds, refunded = activity.refunded(window.opens, window.closes)
    measures_now = _measures(bars[places[-1]] if window.of_last_bar else whole)
    measures_before = _measures(before)
    return {
        "por": window.frame,
        "dias": (window.last_day - window.first_day).days + 1,
        "desde": window.first_day,
        "hasta": window.last_day,
        "cortes": [cut[2] for cut in cuts],
        "totales": _public(whole),
        "serie": series,
        "en_curso": running,
        "canales": _channels(channel_sums, by_kilo, whole),
        "anterior": {
            "desde": timezone.localtime(since).date(),
            "hasta": timezone.localtime(until - datetime.timedelta(microseconds=1)).date(),
            **_public(before),
        },
        "cambio": {name: _change(now, measures_before[name]) for name, now in measures_now.items()},
        "compra_promedio_mxn": _text(whole["revenue"] / len(counted), MONEY_STEP)
        if counted
        else None,
        "horas": activity.busy_hours(visit[0] for visit in counted),
        "entregas": activity.ways_out(visit[1:3] for visit in counted),
        "clientes": activity.customers([visit[3] for visit in counted], window.opens),
        "reembolsos": {"cuantos": refunds, "importe_mxn": _text(refunded, MONEY_STEP)},
    }


def board(window):
    """`sales_in` with the days that bring the window before and the one after, for the arrows.

    There is a way back only while something was sold there, so nobody walks into empty years.
    """
    older = PanelOrder.objects.filter(
        status__in=domain.SALE_STATUSES, created_at__lt=window.opens
    ).order_by()
    return {
        **sales_in(window),
        "antes": window.earlier if older.exists() else None,
        "despues": window.later(timezone.localdate()),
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
    """The sales per cut in the timeframe asked for, as JSON for Ajax and as a page otherwise.

    The guard wraps `dispatch`, so a visitor without a panel session is sent to the access bridge
    whatever the method, and only then does the check of the method (GET and HEAD) run.

    A timeframe or a day that does not exist is a 400 for a caller of the JSON, who sent a request
    that is wrong, and falls back to the last 7 days on the page, where a person edited the address
    by hand and is told so.
    """

    http_method_names = ["get", "head"]

    @method_decorator(vary_on_headers("X-Requested-With"))
    def get(self, request):
        window, warning = asked_window(request.GET)
        if is_ajax(request):
            return self.answer_ajax(window, warning)
        return self.answer_page(request, window, warning)

    def answer_ajax(self, window, warning):
        if warning:
            return JsonResponse({"error": warning}, status=400)
        try:
            payload = board(window)
        except DatabaseError:
            logger.exception("The sales per cut could not be read")
            return JsonResponse({"error": UNAVAILABLE}, status=503)
        return JsonResponse(payload)

    def answer_page(self, request, window, warning):
        window = window or temporalidades.window(temporalidades.DEFAULT)
        context = {
            "por": window.frame,
            "temporalidades": temporalidades.LABELS.items(),
            "aviso": warning,
            "hasta_pedida": None if window.running else window.last_day,
        }
        try:
            context.update(board(window))
        except DatabaseError:
            logger.exception("The sales per cut could not be read")
            context["error"] = UNAVAILABLE
        else:
            context["chart_assets"] = chart_assets()
        return render(request, TEMPLATE, context)
