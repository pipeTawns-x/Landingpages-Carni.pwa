"""The session of an account in the store, and which of its keys still count.

Opening it is not the handoff to the panel.
"""

from datetime import UTC, datetime

from django.contrib.auth import login, logout, update_session_auth_hash

from cuentas.models import LlavesCerradas
from panel.access import PANEL_INVITE_SESSION_KEY
from panel.supabase_auth import VerifiedToken


def abrir_sesion(request, user) -> None:
    """Sign `user` in, with no panel mark; a session that already has it for them keeps it.

    A review invite must not stay behind in the session of a person.
    """
    if PANEL_INVITE_SESSION_KEY in request.session:
        logout(request)
    login(request, user)


def cerrar_las_demas(request, user, llave: VerifiedToken) -> None:
    """Close the sessions `user` has open on other devices; the one of `request` stays as it is.

    Django keeps in each session a hash of the password field. These accounts have no password, so
    a new unusable one, which is random, makes every session opened before it stop working.

    A Supabase key works for an hour and nobody can take it back, so from here on the store takes
    only `llave`, the one of this request, and the ones given after it.
    """
    user.set_unusable_password()
    user.save(update_fields=["password"])
    update_session_auth_hash(request, user)
    LlavesCerradas.objects.update_or_create(
        account_id=llave.user_id, defaults={"valid_from": _dada(llave)}
    )


def llave_cerrada(llave: VerifiedToken) -> bool:
    """Whether the account closed its other sessions after this key was given."""
    return LlavesCerradas.objects.filter(
        account_id=llave.user_id, valid_from__gt=_dada(llave)
    ).exists()


def _dada(llave: VerifiedToken) -> datetime:
    return datetime.fromtimestamp(llave.issued_at, tz=UTC)
