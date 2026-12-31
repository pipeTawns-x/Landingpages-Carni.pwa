"""The accounts the owner does not let in.

It lives in Django: Supabase would need the master key of the project to close an account, and the
store never holds it. A person who is blocked signs in to Supabase and stays at our door.
"""

import uuid

from django.contrib.auth import SESSION_KEY, get_user_model
from django.db import transaction
from django.utils import timezone

from cuentas.models import CuentaBloqueada, Trabajador
from panel.models import Profile

SUSPENDED = "Esta cuenta está suspendida. Escríbenos por WhatsApp."
IS_ADMIN = "Esa cuenta administra la tienda: no se puede bloquear."
WORKS_HERE = "Esa persona trabaja en la tienda. Primero quítala del equipo."


class NoSePuede(ValueError):
    """An account that cannot be blocked. Its text is for the owner."""


def esta_bloqueada(account_id) -> bool:
    return CuentaBloqueada.objects.filter(pk=account_id, lifted_at__isnull=True).exists()


def trae_una_bloqueada(request) -> bool:
    """Whether this browser still holds the session of an account the owner closed.

    Django no longer takes its user, so without asking it would pass for any visitor.
    """
    if request.user.is_authenticated or SESSION_KEY not in request.session:
        return False
    user = get_user_model().objects.filter(pk=request.session[SESSION_KEY], is_active=False).first()
    try:
        return user is not None and esta_bloqueada(uuid.UUID(user.get_username()))
    except ValueError:  # a user of the blue admin, who has no account
        return False


def bloquear(account_id, reason: str, who: str) -> CuentaBloqueada:
    """Close the door to an account, and the sessions it has open."""
    if Profile.objects.filter(pk=account_id, role=Profile.ADMIN).exists():
        raise NoSePuede(IS_ADMIN)
    if Trabajador.objects.filter(account_id=account_id, is_active=True).exists():
        raise NoSePuede(WORKS_HERE)
    with transaction.atomic():
        row, _created = CuentaBloqueada.objects.update_or_create(
            account_id=account_id,
            defaults={
                "reason": reason[:200],
                "blocked_at": timezone.now(),
                "blocked_by": who[:100],
                "lifted_at": None,
            },
        )
        # Django reads the user on every request and drops the session of one that is not active.
        _set_active(account_id, False)
    return row


def levantar(account_id) -> bool:
    """Let the account in again. False when it was not blocked."""
    with transaction.atomic():
        lifted = CuentaBloqueada.objects.filter(pk=account_id, lifted_at__isnull=True).update(
            lifted_at=timezone.now()
        )
        if lifted:
            _set_active(account_id, True)
    return bool(lifted)


def _set_active(account_id, active) -> None:
    get_user_model().objects.filter(username=str(account_id)).update(is_active=active)
