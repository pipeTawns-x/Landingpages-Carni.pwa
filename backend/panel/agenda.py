"""The Agenda of the Asistente: a month, and what has to be done each day.

Two sources meet in the calendar: the notes of the admin (`AgendaNote`: an order taken by phone, a
shift, an ad to make, anything) and the orders of the store still to deliver, on the day they were
promised. `understand` turns a phrase («3 kg de arrachera para la señora Lupita, el jueves a las 2»)
into the fields of a note with rules of its own: no text leaves the server, and the admin reads the
result in the form before saving it.
"""

import calendar
import datetime
import re
from collections import defaultdict

from django.db import DatabaseError
from django.urls import reverse
from django.utils import timezone

from panel.models import AgendaNote
from panel.recordatorios import WhatsAppChannel
from ventas.domain import OPEN_STATUSES
from ventas.models import PanelOrder
from ventas.ventana import DeliveryWindow
from ventas.views.comun import items_summary

# The calendar shows the months around the chosen one, so the year stays well inside `date`.
FIRST_YEAR, LAST_YEAR = 2000, 2100
MONTH = re.compile(r"\d{4}-\d{2}")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
# How many entries of a day fit in its cell.
SHOWN = 3
# A note with no hour is reminded at this one.
MORNING = datetime.time(9)
REMINDERS = (
    ("60", "Una hora antes"),
    ("0", "A la hora"),
    ("1440", "Un día antes"),
    ("", "No avisar"),
)

MONTHS = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]  # fmt: skip
WEEKDAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def parse_month(value) -> tuple[int, int] | None:
    """Return (year, month) for `YYYY-MM`, or None when it is not a real month."""
    if not isinstance(value, str) or not MONTH.fullmatch(value):
        return None
    year, month = int(value[:4]), int(value[5:])
    return (year, month) if FIRST_YEAR <= year <= LAST_YEAR and 1 <= month <= 12 else None


def parse_day(value) -> datetime.date | None:
    """Return the date for `YYYY-MM-DD`, or None."""
    if not isinstance(value, str) or not DAY.fullmatch(value):
        return None
    try:
        day = datetime.date.fromisoformat(value)
    except ValueError:
        return None
    return day if FIRST_YEAR <= day.year <= LAST_YEAR else None


def address(mes=None, dia=None) -> str:
    """The Agenda on a month and a day, `#agenda` at the end. Bad values are left out."""
    params = []
    if parse_month(mes):
        params.append(f"mes={mes}")
    if parse_day(dia):
        params.append(f"dia={dia}")
    query = "?" + "&".join(params) if params else ""
    return f"{reverse('panel:asistente')}{query}#agenda"


def starts_at(day, hour) -> datetime.datetime:
    """When a note begins: its hour, or the morning when it has none."""
    return timezone.make_aware(datetime.datetime.combine(day, hour or MORNING))


def remind_at(day, hour, minutes) -> datetime.datetime | None:
    """When to remind a note: `minutes` before its hour, or in the morning when it has none."""
    if minutes == "":
        return None
    at = starts_at(day, hour)
    if hour is None and int(minutes) < 1440:
        return at
    return at - datetime.timedelta(minutes=int(minutes))


# ---------- The month ----------


def _shift(year, month, delta):
    index = year * 12 + (month - 1) + delta
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def day_label(day):
    return f"{WEEKDAYS[day.weekday()]} {day.day} de {MONTHS[day.month - 1]}"


def when_label(day, hour):
    """«jueves 24 de diciembre, 14:00», or the day alone."""
    return day_label(day) + (f", {hour:%H:%M}" if hour else "")


# «Doña Carmen Ortiz» is Doña Carmen, never Doña.
COURTESY = {
    "don",
    "doña",
    "sr",
    "sra",
    "srita",
    "señor",
    "señora",
    "señorita",
    "maestro",
    "maestra",
}


def short_name(name):
    """What the store calls a customer, short enough for a day of the calendar."""
    words = name.split()
    if not words:
        return "Sin nombre"
    return " ".join(words[: 2 if words[0].lower().rstrip(".") in COURTESY else 1])


def _deliveries(first, last):
    """The open orders by the day the store promised them; none when they cannot be read."""
    found = defaultdict(list)
    window = DeliveryWindow.current()
    try:
        orders = list(PanelOrder.objects.filter(status__in=OPEN_STATUSES))
    except DatabaseError:
        return found
    for order in orders:
        at = timezone.localtime(window.promised_at(order.created_at))
        if first <= at.date() <= last:
            found[at.date()].append(
                {
                    "kind": AgendaNote.Kind.ORDER.value,
                    "time": at.time(),
                    "title": order.customer_name or "Sin nombre",
                    "short": short_name(order.customer_name or ""),
                    "body": items_summary(order.lines),
                    "order": order,
                }
            )
    return found


def _entries(first, last):
    """What each day holds: the orders and the notes, by the hour; what has none goes first."""
    days = _deliveries(first, last)
    for note in AgendaNote.objects.filter(date__range=(first, last)):
        days[note.date].append(
            {
                "kind": note.kind,
                "time": note.time,
                "title": note.title,
                "body": note.body,
                "done": note.done,
                "note": note,
            }
        )
    for entries in days.values():
        entries.sort(key=lambda entry: (entry["time"] or datetime.time.min, entry["title"]))
    return days


def on(day):
    """The entries of one day, by the hour."""
    return _entries(day, day)[day]


def month(query):
    """The calendar of `?mes=`, the day of `?dia=` (today by default) and the form to add a note.

    With `?frase=` the form comes filled with what the phrase says, on its day, and nothing is
    saved until the admin sends it.
    """
    today = timezone.localdate()
    phrase = query.get("frase", "").strip()[:200]
    draft = understand(phrase, today) if phrase else None
    selected = draft["date"] if draft else parse_day(query.get("dia"))
    around = selected or today
    year, number = (not draft and parse_month(query.get("mes"))) or (around.year, around.month)
    if selected is None and (year, number) == (today.year, today.month):
        selected = today

    weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(year, number)
    first, last = weeks[0][0], weeks[-1][-1]
    days = _entries(min(first, today), max(last, today))
    mes = f"{year:04d}-{number:02d}"
    form_day = selected or datetime.date(year, number, 1)
    due = [entry for entry in days.get(today, []) if not entry.get("done")]
    return {
        "mes": mes,
        "dia": selected.isoformat() if selected else "",
        "label": f"{MONTHS[number - 1]} {year}",
        "weekdays": WEEKDAYS,
        "weeks": [
            [
                {
                    "date": day,
                    "in_month": day.month == number,
                    "is_today": day == today,
                    "is_selected": day == selected,
                    "entries": days.get(day, [])[:SHOWN],
                    "more": max(0, len(days.get(day, [])) - SHOWN),
                    "count": len(days.get(day, [])),
                    "url": address(mes, day.isoformat()),
                }
                for day in week
            ]
            for week in weeks
        ],
        "prev_url": address(_shift(year, number, -1)),
        "next_url": address(_shift(year, number, 1)),
        "today_url": address(f"{today:%Y-%m}", today.isoformat()),
        "selected_label": day_label(selected) if selected else "",
        "entries": days.get(selected, []) if selected else [],
        "today_notes": sum("note" in entry for entry in due),
        "phrase": phrase,
        "draft": draft,
        "form": draft or {"title": "", "kind": "nota", "date": form_day, "time": None},
        "kinds": AgendaNote.Kind.choices,
        "reminders": REMINDERS,
        "whatsapp_connected": WhatsAppChannel().connected(),
    }


# ---------- A phrase ----------

PLAIN = str.maketrans("áéíóúüñ", "aeiouun")
AM_PM = r"(?P<{0}>a\.? ?m\b\.?|p\.? ?m\b\.?|de la manana|de la tarde|de la noche)?"
TIMES = (
    re.compile(
        r"\b(?:a|para) las? (?P<h>\d{1,2})(?::(?P<m>\d{2}))?"
        r"(?P<half> y media)?(?P<quarter> y cuarto)?\s*" + AM_PM.format("half_day")
    ),
    re.compile(r"\b(?P<h>\d{1,2}):(?P<m>\d{2})\s*" + AM_PM.format("half_day")),
    re.compile(r"\b(?P<h>\d{1,2})\s*(?P<half_day>a\.? ?m\b\.?|p\.? ?m\b\.?)"),
)
NOON = re.compile(r"\bal? medio ?dia\b")
NEAR = (("pasado manana", 2), ("manana", 1), ("hoy", 0))
WEEKDAY = re.compile(
    r"\b(?:para )?(?:el |este |el proximo )?"
    r"(lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b"
)
DATE = re.compile(
    r"\b(?:para )?(?:el )?(?:dia )?(?P<d>\d{1,2}) de (?P<name>" + "|".join(MONTHS) + r")\b"
    r"|\b(?:para )?(?:el )?(?P<d2>\d{1,2})/(?P<n>\d{1,2})(?:/(?P<y>\d{4}))?\b"
    r"|\b(?:para )?el (?:dia )?(?P<d3>\d{1,2})\b"
)
KIND_WORDS = (
    ("anuncio", r"anuncio|publicar|publicidad|post|historia|reel|video|cartel|facebook|instagram"),
    ("personal", r"turno|descanso|descansa|falta|permiso|vacaciones|nomina|empleado|trabajador"),
    (
        "pedido",
        r"pedido|encargo|kg|kilos?|gramos|piezas?|paquetes?|entregar|recoger|senora?|don|dona",
    ),
)
FILLER = (
    r"(?:recuerdame|avisame|agendame|agenda|anotame|anota|apuntame|apunta|ponme|que|por favor)\b"
)


def _hour(match):
    """The hour of a match. With no a. m. or p. m., one to seven is the afternoon: the shop opens
    from eight to five."""
    parts = match.groupdict()
    hour, minute = int(parts["h"]), int(parts.get("m") or 0)
    minute = 30 if parts.get("half") else 15 if parts.get("quarter") else minute
    half = parts.get("half_day") or ""
    if hour > 23 or minute > 59:
        return None
    after_noon = half.startswith("p") or half in ("de la tarde", "de la noche")
    if (after_noon and hour < 12) or (not half and 1 <= hour <= 7):
        hour += 12
    elif hour == 12 and (half.startswith("a") or half == "de la manana"):
        hour = 0
    return datetime.time(hour, minute)


def _date(match, today):
    parts = match.groupdict()
    day = int(parts["d"] or parts["d2"] or parts["d3"])
    number = MONTHS.index(parts["name"]) + 1 if parts["name"] else int(parts["n"] or today.month)
    try:
        if parts["y"]:
            return datetime.date(int(parts["y"]), number, day)
        found = datetime.date(today.year, number, day)
        if found >= today:
            return found
        if parts["d3"]:
            following = today.replace(day=1) + datetime.timedelta(days=32)
            return following.replace(day=day)
        return found.replace(year=today.year + 1)
    except ValueError:
        return None


def understand(phrase, today):
    """The title, the kind, the day and the hour of a phrase; today when it names no day (`dated`
    says whether it did)."""
    # Same length as the phrase, so a match cuts the same letters from both.
    plain = phrase.lower().translate(PLAIN)
    found = {"date": today, "time": None, "dated": False}
    cuts = []

    def take(match, field, value):
        if value is None:
            return False
        found[field] = value
        found["dated"] |= field == "date"
        cuts.append(match.span())
        return True

    if match := NOON.search(plain):
        take(match, "time", datetime.time(12))
    else:
        for pattern in TIMES:
            if (match := pattern.search(plain)) and take(match, "time", _hour(match)):
                break
    # What the hour used («de la mañana») never counts as a day.
    rest = plain
    for start, end in cuts:
        rest = rest[:start] + " " * (end - start) + rest[end:]
    match = DATE.search(rest)
    if not (match and take(match, "date", _date(match, today))):
        for word, ahead in NEAR:
            if match := re.search(rf"\b(?:para )?{word}\b", rest):
                take(match, "date", today + datetime.timedelta(days=ahead))
                break
        else:
            if match := WEEKDAY.search(rest):
                names = [name.translate(PLAIN) for name in WEEKDAYS]
                ahead = (names.index(match.group(1)) - today.weekday()) % 7 or 7
                take(match, "date", today + datetime.timedelta(days=ahead))

    title = phrase
    for start, end in sorted(cuts, reverse=True):
        title = title[:start] + " " + title[end:]
    title = re.sub(r"\s+([,.;])", r"\1", re.sub(r"\s+", " ", title)).strip(" ,.;-")
    while match := re.match(FILLER, title.lower().translate(PLAIN)):
        title = title[match.end() :].strip(" ,.;-")
    title = title or phrase
    kind = next(
        (kind for kind, words in KIND_WORDS if re.search(rf"\b(?:{words})\b", plain)), "nota"
    )
    return found | {"title": (title[0].upper() + title[1:])[:120], "kind": kind}
