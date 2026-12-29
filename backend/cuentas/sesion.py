"""Opening the session of an account in the store. It is not the handoff to the panel."""

from django.contrib.auth import login, logout, update_session_auth_hash

from panel.access import PANEL_INVITE_SESSION_KEY


def abrir_sesion(request, user) -> None:
    """Sign `user` in, with no panel mark; a session that already has it for them keeps it.

    A review invite must not stay behind in the session of a person.
    """
    if PANEL_INVITE_SESSION_KEY in request.session:
        logout(request)
    login(request, user)


def cerrar_las_demas(request, user) -> None:
    """Close the sessions `user` has open on other devices; the one of `request` stays as it is.

    Django keeps in each session a hash of the password field. These accounts have no password, so
    a new unusable one, which is random, makes every session opened before it stop working.
    """
    user.set_unusable_password()
    user.save(update_fields=["password"])
    update_session_auth_hash(request, user)
