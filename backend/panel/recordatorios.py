"""Reminder channels: how a due reminder of the Agenda reaches someone.

`ReminderChannel` is the interface; the panel's bell and the WhatsApp webhook (Eduardo's n8n)
are two implementations. The webhook URL is the setting `REMINDERS_WHATSAPP_WEBHOOK_URL`; with
it empty the channel does nothing and says «sin conectar».
"""

import json
from dataclasses import dataclass
from typing import Protocol
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.utils import timezone

TIMEOUT_SECONDS = 10
REDIRECT_REFUSED = "el webhook respondió con una redirección"
NOT_CONNECTED = "sin conectar"


@dataclass(frozen=True)
class Delivery:
    ok: bool
    detail: str = ""


class ReminderChannel(Protocol):
    name: str

    def connected(self) -> bool: ...

    def send(self, note) -> Delivery: ...


class PanelChannel:
    """Marks the reminder as delivered in the panel (the bell counts it from `remind_at`)."""

    name = "panel"

    def connected(self) -> bool:
        return True

    def send(self, note) -> Delivery:
        note.sent_at = timezone.now()
        note.save(update_fields=["sent_at", "updated_at"])
        return Delivery(True, "panel")


class NoRedirects(HTTPRedirectHandler):
    """A webhook that answers with a redirect is refused: the payload goes to one URL only."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise OSError(REDIRECT_REFUSED)


def urlopen(request, timeout):
    """Open `request` without following redirects (the one place the network is touched)."""
    return build_opener(NoRedirects).open(request, timeout=timeout)


def whatsapp_url() -> str:
    return (getattr(settings, "REMINDERS_WHATSAPP_WEBHOOK_URL", "") or "").strip()


class WhatsAppChannel:
    """POSTs the reminder as JSON to the webhook that forwards it to WhatsApp."""

    name = "whatsapp"

    def connected(self) -> bool:
        return whatsapp_url().lower().startswith("https://")

    def send(self, note) -> Delivery:
        if not self.connected():
            return Delivery(False, NOT_CONNECTED)
        payload = {
            "id": note.pk,
            "title": note.title,
            "body": note.body,
            "date": note.date.isoformat(),
            "remind_at": note.remind_at.isoformat() if note.remind_at else None,
        }
        request = Request(
            whatsapp_url(),
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 (http/https only)
                status = getattr(response, "status", 200)
        except Exception as error:  # noqa: BLE001
            # Any failure of one call (network, a malformed answer, a refused redirect) must
            # leave the reminder pending and never stop the others. Only the error class is
            # reported: the message may echo the URL, and the payload holds the note.
            return Delivery(False, f"error: {type(error).__name__}")
        if isinstance(status, int) and not 200 <= status < 300:
            return Delivery(False, f"error: HTTP {status}")
        return Delivery(True, "whatsapp")
