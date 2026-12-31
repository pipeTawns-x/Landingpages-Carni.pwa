"""Who may use the panel: admins whose session was opened by a Supabase handoff.

Django keeps no passwords for the people who use the panel. A Supabase admin
signs in at the store, the store hands the token over, and `views.sesion` turns
it into a Django session through the functions below. Every panel view is then
wrapped in `panel_admin_required`, which only lets such a session in: a Django
user created some other way (the admin site, `createsuperuser`) has no marker in
its session and is not a panel admin, whatever its other permissions.
"""

import uuid
from functools import wraps

from django.conf import settings
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.hashers import make_password
from django.http import HttpResponseForbidden
from django.shortcuts import redirect
from django.views.decorators.cache import never_cache

from panel.models import Profile, ReviewInvite
from panel.supabase_auth import VerifiedToken
from ventas.payments.preview import PREVIEW_SETTINGS

# Written to the session by the handoff. Its value is the Supabase user id, the
# same text as the username of the Django user the session belongs to.
PANEL_SESSION_KEY = "panel_supabase_user_id"

# Written next to it when a review invite opened the session. Its value is the id of that
# invite, so the session can be tied to the invite for as long as it lasts.
PANEL_INVITE_SESSION_KEY = "panel_invite_id"

SAFE_METHODS = ("GET", "HEAD", "OPTIONS")

# A session opened by a review invite only looks: whatever changes something is refused, a new door
# included, except in the example preview, where nothing is real. These doors take a POST and
# change nothing in the store: the look of the panel in that browser, and two questions.
OPEN_TO_INVITES = frozenset(
    {"panel:asistente_mensaje", "panel:superficie", "ventas:caja_cotizar"},
)
INVITE_REFUSAL = "Entraste con un enlace de invitado: puedes ver el panel, pero no cambiar nada."


def get_or_create_panel_user_by_id(supabase_user_id: uuid.UUID, email: str = ""):
    """Return the Django user that stands for a Supabase user, creating it on first use.

    The username is the Supabase user id: unique, it never changes, and it is
    what the session marker is compared with. The password is always unusable
    (nothing in Django can sign this user in, only the handoff opens a session)
    and the user is no staff and no superuser, so it does not reach the Django
    admin site. If a password was ever set on it, it is taken away again.

    `email` is informational. An empty one, which is what whoever has no token
    to show passes, never erases the one already stored.
    """
    user_model = get_user_model()
    user, _created = user_model.objects.get_or_create(
        username=str(supabase_user_id),
        defaults={"password": make_password(None), "email": email},
    )

    changed = []
    if user.has_usable_password():
        user.set_unusable_password()
        changed.append("password")
    if email and user.email != email:
        user.email = email
        changed.append("email")
    if changed:
        user.save(update_fields=changed)
    return user


def get_or_create_panel_user(verified: VerifiedToken):
    """Return the Django user for the Supabase user a verified token names.

    The rules are those of `get_or_create_panel_user_by_id`.
    """
    return get_or_create_panel_user_by_id(verified.user_id, verified.email)


def open_panel_session(request, user, invite=None) -> None:
    """Log `user` in and mark the session as one that came from a Supabase handoff.

    A session that a review invite opened also remembers that invite, and lasts only as long as
    it does (see `is_panel_admin`). Any other one forgets it: `login()` keeps the data of a
    session that already belongs to this user, so an old mark would otherwise tie a session of
    the handoff to an invite it has nothing to do with.
    """
    login(request, user)
    # `login()` keeps the key of a session this person already had in the store; the one that opens
    # the panel is always new.
    request.session.cycle_key()
    request.session[PANEL_SESSION_KEY] = user.get_username()
    if invite is None:
        request.session.pop(PANEL_INVITE_SESSION_KEY, None)
    else:
        request.session[PANEL_INVITE_SESSION_KEY] = invite.pk


def is_panel_admin(request) -> bool:
    """Say whether the request carries a handoff session of someone who is still an admin.

    The session has to be one the handoff opened, for its own user, and that
    user has to be an admin in Supabase right now: the role is read on every
    request, so taking it away there ends the access at once and not when the
    session expires.

    A session that a review invite opened has one more condition: the invite
    has to be alive still, not revoked and not expired. Without it, revoking a
    link that leaked would stop new visitors and leave in whoever was already
    in, for up to the eight hours of the session.
    """
    user = request.user
    if not (user.is_authenticated and user.is_active):
        return False

    marker = request.session.get(PANEL_SESSION_KEY)
    if marker != user.get_username():
        return False

    if PANEL_INVITE_SESSION_KEY in request.session and not ReviewInvite.allows_session(
        request.session[PANEL_INVITE_SESSION_KEY]
    ):
        return False

    try:
        supabase_user_id = uuid.UUID(marker)
    except ValueError:
        return False
    return Profile.is_admin(supabase_user_id)


def only_looks(request) -> bool:
    """Whether a review invite opened this session: it looks at the store and changes nothing.

    The example preview is the exception, because nothing in it is real.
    """
    return (
        PANEL_INVITE_SESSION_KEY in request.session and settings.SETTINGS_MODULE != PREVIEW_SETTINGS
    )


def _closed_to_this_session(request) -> bool:
    if request.method in SAFE_METHODS or not only_looks(request):
        return False
    match = request.resolver_match
    return match is None or match.view_name not in OPEN_TO_INVITES


def panel_admin_required(view):
    """Send everyone but a handed-off admin to the access bridge instead of running `view`.

    A session that came from a handoff and no longer qualifies (the admin was
    demoted in Supabase, deactivated here, or the invite that opened it was
    revoked or expired) is closed on the spot instead of being left open. A
    session that never came from one, such as a staff member of the Django
    admin site, is left alone: it is just not a panel session.

    The wrapper carries `panel_admin_required = True` so a test can tell which
    panel routes are guarded and fail when a new one is not.
    """

    @wraps(view)
    @never_cache
    def wrapper(request, *args, **kwargs):
        if not is_panel_admin(request):
            if PANEL_SESSION_KEY in request.session:
                logout(request)
            return redirect("panel:acceso")
        if _closed_to_this_session(request):
            return HttpResponseForbidden(INVITE_REFUSAL, content_type="text/plain; charset=utf-8")
        return view(request, *args, **kwargs)

    wrapper.panel_admin_required = True
    return wrapper
