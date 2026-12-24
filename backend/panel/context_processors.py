"""Context processors of the panel."""

from django.conf import settings


def store_origin(request):
    """Expose the origin of the store, which owns the images the panel shows.

    The logo and the product pictures are files of the store (`/img/...`), not of
    Django, so a template links them as `{{ store_origin }}/img/...`.
    """
    return {"store_origin": settings.STORE_ORIGIN}


BELL_LIMIT = 8


def agenda_campana(request):
    """The bell of the frame: the late orders and the Agenda reminders that are due and not done.

    Only a panel session pays for it, and it costs two counts plus (when there is something to
    show) one short list.
    """
    from django.db import DatabaseError
    from django.utils import timezone

    from panel import agenda
    from panel.access import PANEL_SESSION_KEY
    from panel.models import AgendaNote
    from ventas.ventana import DeliveryWindow

    session = getattr(request, "session", None)
    if session is None or PANEL_SESSION_KEY not in session:
        return {}
    try:
        _, late = DeliveryWindow.current().count()
    except DatabaseError:
        late = 0  # the page itself says when the store cannot be read
    try:
        due = AgendaNote.objects.filter(remind_at__lte=timezone.now(), done=False)
        count = due.count()
        items = list(due.order_by("remind_at")[:BELL_LIMIT]) if count else []
    except DatabaseError:
        count, items = 0, []
    for item in items:
        item.agenda_url = agenda.address(f"{item.date:%Y-%m}", item.date.isoformat())
    return {
        "agenda_campana": {
            "count": late + count,
            "late": late,
            "items": items,
            "more": count - len(items),
        }
    }
