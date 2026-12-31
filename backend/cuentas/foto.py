"""The photo of an account: what the store takes as one, and where it keeps it.

The browser cuts it to a 256 px square before it leaves the phone, which also drops the place and
the camera a photo carries inside. The server does not trust that: it looks at the first bytes,
never at the name or the type the request declares, and keeps to a size.
"""

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from cuentas.models import FotoDeCuenta

MOST_BYTES = 256 * 1024
TOO_BIG = "Esa foto pesa demasiado. Prueba con otra."
NOT_A_PHOTO = "Esa imagen no sirve. Usa una foto en JPG, PNG o WebP."


class FotoRechazada(ValueError):
    """The bytes are not a photo the store takes. Its text is for the customer."""


def tipo_de(data: bytes) -> str | None:
    """The type the bytes themselves say, or None: SVG and HTML have no signature here."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def guardar(account, data: bytes) -> FotoDeCuenta:
    if len(data) > MOST_BYTES:
        raise FotoRechazada(TOO_BIG)
    kind = tipo_de(data)
    if kind is None:
        raise FotoRechazada(NOT_A_PHOTO)
    with transaction.atomic():
        photo, _created = FotoDeCuenta.objects.update_or_create(
            account_id=account,
            defaults={"image": data, "content_type": kind, "updated_at": timezone.now()},
        )
    return photo


def quitar(account) -> None:
    FotoDeCuenta.objects.filter(account_id=account).delete()


def direccion_de(account) -> str | None:
    """Where the browser asks for the photo of `account`, or None. A new photo, a new address."""
    changed = (
        FotoDeCuenta.objects.filter(account_id=account).values_list("updated_at", flat=True).first()
    )
    return f"{reverse('api:foto')}?v={int(changed.timestamp() * 1000)}" if changed else None
