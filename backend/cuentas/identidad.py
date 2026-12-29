"""Who is asking: the one place that says which account a request belongs to."""

import uuid

from panel.access import PANEL_INVITE_SESSION_KEY


def cuenta_de(request) -> uuid.UUID | None:
    """The Supabase id of the account that signed in, or None for a visitor.

    It comes from `request.user`, which only the session or the verified token can set: never from
    the address, the body or the text of a message. The username of an account is its Supabase id
    (`panel/access.py`); the users of the blue admin have another kind of name and no account. A
    review invite is a pass to look at the panel, not an account, so it has no purchases to show.
    """
    user = getattr(request, "user", None)
    if user is None or not (user.is_authenticated and user.is_active):
        return None
    if PANEL_INVITE_SESSION_KEY in getattr(request, "session", {}):
        return None
    try:
        return uuid.UUID(user.get_username())
    except ValueError:
        return None
