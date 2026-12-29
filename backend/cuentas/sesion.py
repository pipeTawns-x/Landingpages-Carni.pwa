"""Opening the session of an account in the store. It is not the handoff to the panel."""

from django.contrib.auth import login, logout

from panel.access import PANEL_INVITE_SESSION_KEY


def abrir_sesion(request, user) -> None:
    """Sign `user` in, with no panel mark; a session that already has it for them keeps it.

    A review invite must not stay behind in the session of a person.
    """
    if PANEL_INVITE_SESSION_KEY in request.session:
        logout(request)
    login(request, user)
