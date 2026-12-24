"""Send the due reminders of the Agenda once each (run it from a scheduler, every minute or so)."""

from django.core.management.base import BaseCommand
from django.utils import timezone

from panel.models import AgendaNote
from panel.recordatorios import NOT_CONNECTED, Delivery, PanelChannel, WhatsAppChannel


def deliver(channel, note):
    """A channel that breaks did not deliver: the reminder goes back to the queue."""
    try:
        return channel.send(note)
    except Exception as error:  # noqa: BLE001 (whatever broke, nobody got the reminder)
        return Delivery(False, f"error: {type(error).__name__}")


class Command(BaseCommand):
    help = "Envía los recordatorios vencidos de la agenda; cada uno una sola vez (campo sent_at)."

    def handle(self, *args, **options):
        due = AgendaNote.objects.filter(
            remind_at__lte=timezone.now(), done=False, sent_at__isnull=True
        )
        panel, whatsapp = PanelChannel(), WhatsAppChannel()
        sent = pending = 0
        for note in due:
            # Claim the note before sending: only the run whose UPDATE changes the row owns it,
            # so two overlapping runs never send the same reminder twice.
            claimed = AgendaNote.objects.filter(pk=note.pk, sent_at__isnull=True).update(
                sent_at=timezone.now()
            )
            if not claimed:
                continue
            if note.whatsapp:
                result = deliver(whatsapp, note)
                if not result.ok:
                    AgendaNote.objects.filter(pk=note.pk).update(sent_at=None)
                    pending += 1
                    self.stdout.write(f"WhatsApp: {result.detail} (nota {note.pk} queda pendiente)")
                    continue
            panel.send(note)
            sent += 1
        self.stdout.write(f"Recordatorios enviados: {sent}. Pendientes: {pending}.")
        if pending and not whatsapp.connected():
            self.stdout.write(f"WhatsApp: {NOT_CONNECTED}.")
