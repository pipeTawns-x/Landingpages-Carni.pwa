"""The chat of the Asistente: questions about the store, answered with its own data.

By rules, not by an AI model: a question is matched against the few things the panel can tell and
the answer is read from the tables at that moment. No text leaves the server and nothing of the
conversation is kept. `reply` is the only door; `parciales/chat_respuesta.html` draws what it
returns, for the page and for the script alike.

The phone identifies a customer, never the name: two people can share a name.
"""

import datetime
import re
from dataclasses import dataclass, field
from decimal import Decimal

from django.db import DatabaseError
from django.urls import reverse
from django.utils import timezone

from inventory.models import Product, Promotion
from panel import agenda, metrics
from panel import inventario as pages
from panel.clientes import mask_phone
from ventas import domain, productividad, segundo_lote
from ventas.activity import phone_key
from ventas.models import PanelOrder
from ventas.ventana import DeliveryWindow
from ventas.views.comun import items_summary
from ventas.views.grafica import sales_by_cut

QUESTION_MAX = 300
# How many rows an answer shows, and how many orders are read to find a phone.
ROWS = 5
ORDERS_READ = 2000

# What the greeting offers: an icon (parciales/icono_vivo.html), its name and the question it asks.
START = (
    ("grafica", "Ventas de hoy", "¿Cuánto vendimos hoy?"),
    ("estrella", "Lo más vendido", "¿Qué se vende más?"),
    ("stock", "Por reponer", "¿Qué falta por reponer?"),
    ("venta", "Pedidos", "¿Cómo van los pedidos?"),
    ("calendario", "Mañana", "¿Qué hay mañana?"),
    ("recibo", "Una cuenta", "Dame la cuenta de un cliente"),
)
HELP = "Puedo decirte las ventas, los pedidos, el stock, la agenda o la cuenta de un cliente."

ACCOUNTS_CLOSED = "Las cuentas de los clientes solo las ve la administradora."


@dataclass
class Row:
    name: str
    value: str = ""
    note: str = ""
    url: str = ""
    alert: bool = False


@dataclass
class Draft:
    """A change of the Agenda for the admin to confirm: one form with one button."""

    title: str
    detail: str
    action: str
    button: str
    fields: list[tuple[str, str]] = field(default_factory=list)
    kind: str = agenda.AgendaNote.Kind.NOTE.value
    # What was typed, to write it again.
    phrase: str = ""


@dataclass
class Reply:
    """One message of the assistant: what it says, the data under it and what can come next."""

    text: str
    rows: list[Row] = field(default_factory=list)
    links: list[tuple[str, str]] = field(default_factory=list)
    asks: tuple[str, ...] = ()
    draft: Draft | None = None
    # The question in plain words, with its context: what the next «¿y ayer?» is about.
    about: str = ""
    # How many rows do not fit: an answer shows the first `ROWS` and says how many more there are.
    more: int = field(init=False, default=0)

    def __post_init__(self):
        self.more = max(0, len(self.rows) - ROWS)
        self.rows = self.rows[:ROWS]


@dataclass(frozen=True)
class Ask:
    raw: str
    # Small letters with no accents: what was typed, and the same with the question it follows.
    fresh: str
    text: str
    today: datetime.date
    # Off when a review invite asks: no answer names a customer or opens an account.
    accounts: bool = True

    def name(self, customer):
        return customer if self.accounts else ""


def _plain(text):
    return text.lower().translate(agenda.PLAIN)


def _money(value):
    return f"${Decimal(value):,.2f}"


def _amount(value):
    return format(Decimal(value).normalize(), "f")


def _many(count, one, more=None):
    return f"{count} {one if count == 1 else more or one + 's'}"


# ---------- When ----------

WEEKDAY = r"(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo)"
WHEN = (
    rf"\b(?:hoy|ayer|pasado manana|manana|(?:(?:esta|la|en la) )?semana|(?:(?:este|el) )?mes"
    rf"|(?:(?:los )?(?:ultimos )?)?(?:7|30) dias|(?:el |este )?{WEEKDAY})\b"
)


def _period(ask, default="hoy"):
    """What to call the period a question names, its last day and how many days it has."""
    text, today = ask.text, ask.today
    if re.search(r"\bayer\b", text):
        return "Ayer", today - datetime.timedelta(days=1), 1
    if re.search(r"\b30 dias\b", text):
        return "En los últimos 30 días", today, 30
    if re.search(r"\bmes\b", text):
        return f"En lo que va de {agenda.MONTHS[today.month - 1]}", today, today.day
    week = re.search(r"\b(?:semana|7 dias)\b", text)
    if week or (default == "semana" and not re.search(r"\bhoy\b", text)):
        return "En los últimos 7 días", today, 7
    return "Hoy", today, 1


# ---------- Products ----------


def _words(text):
    """The words of a text in the singular: near enough to compare two of them."""
    found = set()
    for word in re.findall(r"[a-z0-9]+", _plain(text)):
        if len(word) > 4 and re.search(r"[clnr]es$", word):  # bisteces, jamones, naturales
            word = word[:-2]
        elif len(word) > 3 and word.endswith("s"):
            word = word[:-1]
        found.add(word)
    return found


# Words of the name of a product that say nothing on their own; a number only names a package.
LOOSE_WORDS = _words(
    "a al con de del el en la las lo los para por sin t y carne kilo oferta persona "
    "chico grande media mitad entero especial un una"
)
NUMBERS = _words("uno dos tres cuatro cinco")


def _named(ask):
    """The products a question names: the ones that share the most words with it."""
    products = list(
        Product.objects.filter(is_active=True)
        .prefetch_related(Promotion.of_today())
        .order_by("name")
    )
    for text in dict.fromkeys((ask.fresh, ask.text)):
        asked = _words(text) - LOOSE_WORDS
        if "paquete" not in asked:
            asked -= NUMBERS
        scored = [(len(asked & (_words(p.name) - LOOSE_WORDS)), p) for p in products]
        best = max((score for score, _ in scored), default=0)
        if best:
            found = [p for score, p in scored if score == best]
            # «arrachera» is Arrachera before Fajita de Arrachera.
            return sorted(found, key=lambda p: (len(_words(p.name) - LOOSE_WORDS), p.name))
    return []


def _product_row(product, bundles):
    price = f"{_money(product.current_price)} / {product.unit_label}"
    url = reverse("inventory:detail", args=[product.pk])
    before = "" if product.sale_price is None else f", antes {_money(product.price_per_kg)}"
    if product.pk in bundles:
        return Row(product.name, price, f"Se arma con el stock de sus cortes{before}", url)
    if product.stock <= 0:
        return Row(product.name, price, f"Sin stock{before}", url, alert=True)
    unit = "pz" if product.stock_unit == "piece" else "kg"
    return Row(product.name, price, f"{product.stock_display} {unit} en stock{before}", url)


def _product(ask):
    found = _named(ask)
    if not found:
        return None
    bundles = set(
        Product.objects.filter(package__isnull=False, pk__in=[p.pk for p in found]).values_list(
            "pk", flat=True
        )
    )
    rows = [_product_row(product, bundles) for product in found]
    text = "Así está:" if len(found) == 1 else f"Encontré {len(found)}:"
    asks = (f"¿Cuánto vendimos de {found[0].name} esta semana?",) if len(found) == 1 else ()
    return Reply(text, rows, asks=asks)


# ---------- Sales ----------


def _cut_row(cut):
    amount = f"{_amount(cut['kilos'])} kg" if cut["kilos"] is not None else f"{cut['piezas']} pz"
    note = f"{amount} en {_many(cut['pedidos'], 'pedido')}"
    return Row(cut["nombre"], _money(cut["ingresos_mxn"]), note, cut["url"])


def _sales(ask):
    label, last, days = _period(ask)
    board = sales_by_cut(last, days)
    named = _named(ask)
    if named:
        ids = {product.pk for product in named}
        rows = [_cut_row(cut) for cut in board["cortes"] if cut["id"] in ids]
        what = named[0].name if len(named) == 1 else _many(len(named), "producto")
        if not rows:
            return Reply(f"{label} no hay ventas de {what}.", asks=("¿Qué se vende más?",))
        total = sum(Decimal(cut["ingresos_mxn"]) for cut in board["cortes"] if cut["id"] in ids)
        return Reply(f"{label}, {what}: {_money(total)}.", rows, asks=_other_days(days))
    totals = board["totales"]
    if not totals["pedidos"]:
        text = "Hoy todavía no hay ventas." if label == "Hoy" else f"{label} no hay ventas."
        return Reply(text, asks=_other_days(days))
    verb = {"Hoy": "van", "Ayer": "fueron"}.get(label, "van")
    orders = _many(totals["pedidos"], "pedido")
    text = f"{label} {verb} {_money(totals['ingresos_mxn'])} en {orders}"
    if totals["pedidos"] > 1:
        text += f", {_money(board['compra_promedio_mxn'])} en promedio"
    text += "."
    change = board["cambio"]["ingresos"]
    if days in (7, 30) and change not in (None, "0"):
        side = "menos" if change.startswith("-") else "más"
        text += f" Es {change.lstrip('-')} % {side} que los {days} días de antes."
    rows = [_cut_row(cut) for cut in board["cortes"][:3]]
    return Reply(text, rows, [("Ver las ventas", reverse("panel:inicio"))], _other_days(days))


def _other_days(days):
    return ("¿Y ayer?", "¿Y esta semana?") if days == 1 else ("¿Y hoy?", "¿Y este mes?")


def _best(ask):
    label, last, days = _period(ask, default="semana")
    cuts = sales_by_cut(last, days)["cortes"]
    if not cuts:
        return Reply(f"{label} no hay ventas.", asks=("¿Y este mes?",))
    asks = ("¿Y hoy?", "¿Y este mes?", "¿Qué falta por reponer?")
    return Reply(
        f"{label}, lo que más se vende:", [_cut_row(cut) for cut in cuts[:ROWS]], asks=asks
    )


# ---------- Orders and customers ----------

PHONE = re.compile(r"\+?\d(?:[\s().-]*\d){9,12}")
# The code of an order: eight characters, one digit at least.
ORDER = re.compile(r"\b(?=[a-f]*\d)[0-9a-f]{8}\b")
# And its number of the day: «#14», «pedido 14», «pedido número 14».
DAILY = re.compile(r"(?:#|\bpedido (?:numero )?)(\d{1,4})\b")


def _day_words(moment):
    day = timezone.localtime(moment).date()
    today = timezone.localdate()
    if day == today:
        return "hoy"
    return "ayer" if (today - day).days == 1 else f"{day.day} de {agenda.MONTHS[day.month - 1]}"


def _order_row(order, name="", alert=False):
    status = domain.status_label(order.status, order.delivery_type)
    note = ", ".join(
        part for part in (status, _day_words(order.created_at), items_summary(order.lines)) if part
    )
    return Row(
        name or f"#{order.folio}",
        _money(order.total_mxn),
        note,
        reverse("ventas:pedido_detalle", args=[order.pk]),
        alert=alert,
    )


def _account(ask):
    """What a customer owes and bought, by the phone or by the number of an order."""
    if not ask.accounts:
        return Reply(ACCOUNTS_CLOSED)
    if match := ORDER.search(ask.fresh):
        orders = list(PanelOrder.objects.filter(order_id__startswith=match.group())[:ROWS])
        missing = f"No encontré el pedido #{match.group()}."
        fallback = f"Pedido #{match.group()}"
    elif match := PHONE.search(ask.fresh):
        key = phone_key(match.group())
        recent = PanelOrder.objects.exclude(customer_phone__isnull=True).order_by("-created_at")
        orders = [one for one in recent[:ORDERS_READ] if phone_key(one.customer_phone) == key]
        fallback = f"El teléfono {mask_phone(key)}"
        missing = f"{fallback} no tiene pedidos."
    elif match := DAILY.search(ask.fresh):
        # The numbers start again every day: the newest one is the one people talk about, and the
        # row says its day.
        same = PanelOrder.objects.filter(daily_number=int(match.group(1)))
        orders = list(same.order_by("-created_at")[:1])
        missing = f"No encontré el pedido #{match.group(1)}."
        fallback = f"Pedido #{match.group(1)}"
    else:
        return Reply("¿De quién? Dime su teléfono a 10 dígitos o el número del pedido.")
    if not orders:
        return Reply(missing)
    who = next((one.customer_name.strip() for one in orders if one.customer_name), "") or fallback
    owed = [one for one in orders if one.status == "pending"]
    if owed:
        total = _money(sum(one.total_mxn for one in owed))
        text = f"{who}: por cobrar {total} de {_many(len(owed), 'pedido')}."
    else:
        bought = [one for one in orders if one.status != "cancelled"]
        total = _money(sum((one.total_mxn for one in bought), Decimal(0)))
        text = f"{who} no debe nada. Lleva {_many(len(bought), 'compra')} por {total}."
    rows = [_order_row(one, alert=one.status == "pending") for one in orders]
    return Reply(text, sorted(rows, key=lambda row: not row.alert))


def _unpaid(ask):
    owed = list(PanelOrder.objects.filter(status="pending").order_by("created_at"))
    if not owed:
        return Reply("No hay nada por cobrar.", asks=("¿Cuánto vendimos hoy?",))
    total = _money(sum(one.total_mxn for one in owed))
    rows = [_order_row(one, ask.name(one.customer_name)) for one in owed]
    return Reply(f"Por cobrar: {total} en {_many(len(owed), 'pedido')}.", rows)


def _orders(ask):
    day = agenda.understand(ask.text, ask.today)["date"]
    if day != ask.today:
        return _day(ask)
    window = DeliveryWindow.current()
    found = list(PanelOrder.objects.filter(status__in=domain.OPEN_STATUSES).order_by("created_at"))
    asks = ("¿Quién despacha más?", "¿Qué falta por cobrar?")
    if not found:
        return Reply("No hay pedidos abiertos.", asks=asks)
    late = sum(window.is_late(one) for one in found)
    text = f"Hay {_many(len(found), 'pedido abierto', 'pedidos abiertos')}"
    if late:
        text += f" y {late} {'va atrasado' if late == 1 else 'van atrasados'}"
    # From the oldest, so the late ones go first.
    rows = [_order_row(one, ask.name(one.customer_name), window.is_late(one)) for one in found]
    return Reply(f"{text}.", rows, [("Ver los pedidos", reverse("orders:board"))], asks)


def _second_batch(ask):
    waiting = segundo_lote.monitor().waiting
    if not waiting:
        return Reply("Ningún pedido espera mercancía.", asks=("¿Cómo van los pedidos?",))
    rows = [
        Row(
            ask.name(one.customer) or f"#{one.order.folio}",
            note=", ".join(missing.text for missing in one.missing),
            url=reverse("ventas:pedido_detalle", args=[one.order.pk]),
        )
        for one in waiting
    ]
    return Reply(f"{_many(len(waiting), 'pedido espera', 'pedidos esperan')} mercancía:", rows)


def _team(ask):
    label, _, days = _period(ask, default="semana")
    window = "hoy" if days == 1 else "30d" if days >= 28 or "mes" in label else "7d"
    people = [one for one in productividad.ranking(window) if one["rank"].orders]
    when = {
        "hoy": "Hoy",
        "7d": "En los últimos 7 días",
        "30d": "En los últimos 30 días",
    }[window]
    if not people:
        return Reply(f"{when} nadie ha despachado pedidos.", asks=("¿Cómo van los pedidos?",))
    rows = [
        Row(
            one["name"],
            f"{one['percent']} %",
            f"{_many(one['rank'].orders, 'pedido')}, {one['avg_label']} por pedido",
        )
        for one in people
    ]
    return Reply(
        f"{when}, quien más despacha es {people[0]['name']}.",
        rows,
        [("Ver a los trabajadores", reverse("panel:trabajadores"))],
    )


# ---------- Stock and discounts ----------


def _restock(ask):
    low = metrics.low_stock()
    if not low:
        return Reply("No falta nada por reponer.", asks=("¿Qué se vende más?",))
    out = sum(row["is_out"] for row in low)
    text = f"{_many(len(low), 'producto')} por reponer"
    text += f", {out} ya sin stock." if out else "."
    rows = [
        Row(
            row["name"],
            "Sin stock" if row["is_out"] else f"{row['stock']} {row['unit']}",
            url=pages.address(q=row["name"]),
            alert=row["is_out"],
        )
        for row in low
    ]
    level = "agotado" if low[-1]["is_out"] else ""
    return Reply(
        text, rows, [("Ver el stock", pages.address(estado=level))], ("¿Qué se vende más?",)
    )


def _off(promotion):
    if promotion.kind == promotion.Kind.PERCENT:
        return f"-{_amount(promotion.value)} %"
    money = _money(promotion.value)
    return money if promotion.kind == promotion.Kind.FIXED_PRICE else f"-{money}"


def _until(moment):
    day = _day_words(moment)
    return "Hasta hoy" if day == "hoy" else f"Hasta el {day}"


def _discounts(ask):
    named = _named(ask)
    target = pages.address("descuentos", producto=named[0].pk) if len(named) == 1 else ""
    links = [("Poner un descuento", target or pages.address("descuentos"))]
    found = list(Promotion.running().select_related("product").order_by("ends_at"))
    if not found:
        return Reply("No hay descuentos corriendo.", links=links)
    rows = [Row(one.product.name, _off(one), _until(one.ends_at)) for one in found]
    return Reply(f"{_many(len(found), 'descuento')} corriendo:", rows, links)


# ---------- Agenda ----------

NOTE_VERB = re.compile(
    r"(?:por favor )?(?:agenda|anota|apunta|recuerda|avisa|programa|pon)(?:r|me|nos)?\b"
)
AGENDA_OF = re.compile(rf"(?:la |mi )?agenda(?: (?:de|del|para))?(?: el| la)? ?(?:{WHEN})?")
QUESTION = re.compile(r"[¿?]|^(?:que|cuant|como|quien|cual|cuando|donde|hay|dame|dime)")
QUANTITY = re.compile(r"\b\d+(?:[.,]\d+)? ?(?:kg|kilos?|gr?|gramos|piezas?|pzas?|paquetes?)\b")


def _note(ask):
    """What has to be written in the Agenda, for the admin to confirm: nothing is saved here."""
    ordered = NOTE_VERB.match(ask.fresh)
    if ordered and AGENDA_OF.fullmatch(ask.fresh) and ask.fresh != ordered.group():
        return None  # «agenda de mañana» reads it
    if ordered and not ask.fresh[ordered.end() :].strip(" ,.:"):
        return Reply("¿Qué apunto? Dime qué es, el día y la hora.")
    found = agenda.understand(ask.raw, ask.today)
    if not ordered:
        # An order said without the verb: it has an amount or an hour, and it is not a question.
        order = found["time"] or (found["dated"] and QUANTITY.search(ask.fresh))
        if QUESTION.search(ask.raw.lower()) or not order:
            return None
    kind = agenda.AgendaNote.Kind(found["kind"])
    hour = f"{found['time']:%H:%M}" if found["time"] else ""
    draft = Draft(
        title=found["title"],
        detail=f"{kind.label}, {agenda.when_label(found['date'], found['time'])}",
        action=reverse("panel:agenda_crear"),
        button="Guardar",
        fields=[
            ("title", found["title"]),
            ("kind", kind.value),
            ("date", found["date"].isoformat()),
            ("time", hour),
            ("avisar", agenda.REMINDERS[0][0]),
        ],
        kind=kind.value,
        phrase=ask.raw,
    )
    return Reply("Lo apunto así. ¿Está bien?", draft=draft)


# What the assistant can do to a note that exists: the words that ask it, the door and its button.
CHANGES = (
    (re.compile(r"(?:mueve|cambia|pasa|recorre|reprograma)(?:r|me|la|lo)?\b"), "mover", "Mover"),
    (re.compile(r"(?:borra|cancela|quita|elimina)(?:r|me|la|lo)?\b"), "borrar", "Borrar"),
    (re.compile(r"(?:ya (?:quedo|hice|termine|esta list[ao])|marca)\b"), "hecha", "Ya quedó"),
)
NOT_A_NOTE = re.compile(
    r"\b(?:descuento|promocion|oferta|precio|pedido|producto|stock|cuenta|venta)"
)


def _change(ask):
    """Move, delete or finish a note of the Agenda, for the admin to confirm."""
    matches = ((verb.match(ask.fresh), door, button) for verb, door, button in CHANGES)
    asked, door, button = next((one for one in matches if one[0]), (None, "", ""))
    if not asked:
        return None
    found = agenda.understand(ask.raw, ask.today)
    words = _words(found["title"]) - _words(asked.group()) - LOOSE_WORDS
    notes = agenda.AgendaNote.objects.filter(done=False, date__gte=ask.today)
    scored = [(len(words & _words(note.title)), note) for note in notes]
    best = max((score for score, _ in scored), default=0)
    close = [note for score, note in scored if score == best]
    if not best:
        if NOT_A_NOTE.search(ask.fresh):
            return None
        return Reply("No encontré ese pendiente en la agenda.", asks=("¿Qué hay hoy?",))
    if len(close) > 1:
        rows = [Row(note.title, note=agenda.when_label(note.date, note.time)) for note in close]
        return Reply("Hay más de uno. Dime cuál, con más palabras:", rows)
    note = close[0]
    detail, fields = agenda.when_label(note.date, note.time), []
    if door == "mover":
        if not (found["dated"] or found["time"]):
            return Reply(f"¿Para cuándo? Dime el día o la hora nueva de «{note.title}».")
        day = found["date"] if found["dated"] else note.date
        hour = found["time"] or note.time
        detail = f"Del {detail} al {agenda.when_label(day, hour)}"
        fields = [("date", day.isoformat()), ("time", f"{hour:%H:%M}" if hour else "")]
    draft = Draft(
        title=note.title,
        detail=detail,
        action=reverse(f"panel:agenda_{door}", args=[note.pk]),
        button=button,
        fields=fields,
        kind=note.kind,
        phrase=ask.raw,
    )
    return Reply("¿Lo hago?", draft=draft)


def _day(ask):
    """What the Agenda holds one day: the orders to deliver and the notes."""
    day = agenda.understand(ask.text, ask.today)["date"]
    entries = [one for one in agenda.on(day) if not one.get("done")]
    ahead = (day - ask.today).days
    label = {0: "Hoy", 1: "Mañana"}.get(ahead, f"El {agenda.day_label(day)}")
    link = [("Ver la agenda", agenda.address(f"{day:%Y-%m}", day.isoformat()))]
    if not entries:
        return Reply(f"{label} no hay nada en la agenda.", links=link)
    orders = sum("order" in one for one in entries)
    notes = len(entries) - orders
    parts = [_many(orders, "pedido") + " por entregar"] if orders else []
    parts += [_many(notes, "pendiente")] if notes else []
    rows = [
        Row(one["title"], f"{one['time']:%H:%M}" if one["time"] else "", one["body"])
        for one in entries
    ]
    return Reply(f"{label} hay {' y '.join(parts)}.", rows, link)


# ---------- Which rule answers ----------


def _hello(ask):
    return Reply(HELP, asks=tuple(question for _, _, question in START[:4]))


def _new_sale(ask):
    return Reply("Ábrela aquí:", links=[("Nueva venta", reverse("ventas:nueva"))])


def _thanks(ask):
    return Reply("Para eso estoy.")


# The first rule whose words are in the question and that has something to say answers it.
RULES = (
    (r"", _change),
    (r"", _note),
    (r"\b(?:por|sin|falta) (?:cobrar|pagar)\b|\bquien(?:es)? (?:me |nos )?debe", _unpaid),
    (r"\bcuenta\b|\bdebe\b|\bcobr[ao]", _account),
    (r"^\W*\+?[\d\s().-]{10,}\W*$|^#?[0-9a-f]{8}$|^#\d{1,4}$", _account),
    (r"\bquien\b.*\b(?:despach|trabaj|entreg|atiend)|productiv|\bemplead|\btrabajador|\bequipo\b"
     r"|\branking\b", _team),
    (r"segundo lote|esperan? (?:mercancia|stock)|sin surtir", _second_batch),
    (r"\bdescuento|\bpromocion|\boferta|\brebaja", _discounts),
    (r"\bnueva venta\b|\b(?:registr|hac|hag)\w* (?:una )?venta\b", _new_sale),
    (r"\bvend\w* mas\b|\bmas (?:se )?vend|\bmas venta|\btop\b|\bestrella\b"
     r"|\bmejor(?:es)? (?:corte|producto)", _best),
    (r"\bvend|\bventas?\b|\bingres|\bllevamos\b|\bganamos\b|\bfactur|\bcorte (?:de caja|del dia)",
     _sales),
    (r"\bpedidos?\b|\bentreg|\batrasad|\btablero\b", _orders),
    (r"", _product),
    (r"\bfalta|\bagotad|\brepon|\bresurt|\bstock\b|\binventario\b|\bcompr|\bacab|\bpoco\b",
     _restock),
    (rf"\bagenda\b|\bpendientes?\b|\btareas?\b|\brecordatorio|\bque (?:hay|toca)\b|\bturno|{WHEN}",
     _day),
    (r"^\W*(?:hola|buen[oa]s|que tal|hey)\b|\bayuda|\bque (?:puedes|sabes)", _hello),
    (r"\bgracias\b", _thanks),
)  # fmt: skip


def reply(question, previous="", *, accounts=True):
    """Answer one question. `previous` is the `about` of the last answer, for «¿y ayer?».

    With `accounts` off (a review invite asks) no answer names a customer or opens an account.
    """
    raw = " ".join(question.split())[:QUESTION_MAX]
    fresh = _plain(raw).strip(" ¿?¡!.")
    text = fresh
    if previous and re.match(r"y\b", fresh):
        before = re.sub(WHEN, " ", _plain(previous)[:QUESTION_MAX])
        text = " ".join(f"{before} {fresh[1:]}".split())
    ask = Ask(raw, fresh, text, timezone.localdate(), accounts)
    if not fresh:
        return _hello(ask)
    try:
        for words, answer in RULES:
            if re.search(words, text) and (found := answer(ask)):
                found.about = text
                return found
    except DatabaseError:
        return Reply("No pude leer los datos en este momento. Inténtalo otra vez.", about=text)
    asks = tuple(one for _, _, one in START[:3])
    return Reply(f"Eso todavía no lo sé contestar. {HELP}", asks=asks, about=text)
