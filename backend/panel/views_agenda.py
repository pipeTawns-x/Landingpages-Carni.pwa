"""POST doors of the Agenda: add a note, move it, mark it done, delete it.

Each one answers a redirect back to the Asistente, on the same month and day, at `#agenda`. The
chat of the Asistente uses the same doors: its script gets the answer as one more message.
"""

import datetime

from django.contrib import messages
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from panel import agenda
from panel.access import PANEL_SESSION_KEY, panel_admin_required
from panel.asistente import Reply
from panel.models import AgendaNote
from ventas.views.grafica import is_ajax


def _back(request) -> HttpResponseRedirect:
    return redirect(agenda.address(request.POST.get("mes"), request.POST.get("dia")))


def _parse_time(raw):
    """Return (time or None, error text)."""
    raw = (raw or "").strip()
    if not raw:
        return None, ""
    try:
        return datetime.time.fromisoformat(raw).replace(tzinfo=None), ""
    except ValueError:
        return None, "La hora no es válida."


def _in_chat(request, text, status=200):
    context = {"reply": Reply(text), "saved": status == 200}
    return render(request, "panel/parciales/chat_respuesta.html", context, status=status)


def _refuse(request, error) -> HttpResponse:
    if is_ajax(request):
        return _in_chat(request, error, status=422)
    messages.error(request, error)
    return _back(request)


def _done(request, text, day=None) -> HttpResponse:
    """Say it in the chat, or on the Agenda on the day of the note, so it is on the screen."""
    if is_ajax(request):
        return _in_chat(request, text)
    messages.success(request, text)
    if day is None:
        return _back(request)
    return redirect(agenda.address(f"{day:%Y-%m}", day.isoformat()))


@panel_admin_required
@require_POST
def crear(request):
    title = (request.POST.get("title") or "").strip()
    body = (request.POST.get("body") or "").strip()
    kind = request.POST.get("kind") or AgendaNote.Kind.NOTE
    day = agenda.parse_day(request.POST.get("date"))
    hour, hour_error = _parse_time(request.POST.get("time"))
    remind = request.POST.get("avisar", "")
    error = ""
    if not title or len(title) > 120:
        error = "Escribe qué hay que hacer, en 120 caracteres o menos."
    elif len(body) > 1000:
        error = "La nota admite hasta 1000 caracteres."
    elif kind not in AgendaNote.Kind.values:
        error = "Elige qué tipo de pendiente es."
    elif day is None:
        error = "Elige un día válido."
    elif hour_error:
        error = hour_error
    elif remind not in dict(agenda.REMINDERS):
        error = "Elige cuándo avisarte."
    if error:
        return _refuse(request, error)
    AgendaNote.objects.create(
        title=title,
        kind=kind,
        body=body,
        date=day,
        time=hour,
        remind_at=agenda.remind_at(day, hour, remind),
        whatsapp=request.POST.get("whatsapp") in ("1", "on", "true"),
        created_by=str(request.session.get(PANEL_SESSION_KEY, "")),
    )
    return _done(request, f"Quedó en la agenda: {title} ({agenda.when_label(day, hour)}).", day)


@panel_admin_required
@require_POST
def mover(request, pk):
    """Change the day and the hour of a note; its reminder keeps the same time ahead."""
    note = get_object_or_404(AgendaNote, pk=pk)
    day = agenda.parse_day(request.POST.get("date"))
    hour, error = _parse_time(request.POST.get("time"))
    if day is None:
        error = "Elige un día válido."
    if error:
        return _refuse(request, error)
    if note.remind_at:
        ahead = agenda.starts_at(note.date, note.time) - note.remind_at
        note.remind_at, note.sent_at = agenda.starts_at(day, hour) - ahead, None
    note.date, note.time = day, hour
    note.save(update_fields=["date", "time", "remind_at", "sent_at", "updated_at"])
    return _done(request, f"{note.title} pasó al {agenda.when_label(day, hour)}.", day)


@panel_admin_required
@require_POST
def hecha(request, pk):
    note = get_object_or_404(AgendaNote, pk=pk)
    note.done = not note.done
    note.save(update_fields=["done", "updated_at"])
    if is_ajax(request):
        return _in_chat(request, f"{'Quedó' if note.done else 'Sigue pendiente'}: {note.title}.")
    return _back(request)


@panel_admin_required
@require_POST
def borrar(request, pk):
    note = get_object_or_404(AgendaNote, pk=pk)
    note.delete()
    return _done(request, "Se borró de la agenda.")
