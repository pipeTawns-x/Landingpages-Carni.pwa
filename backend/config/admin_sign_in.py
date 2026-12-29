"""The sign-in of the Django admin, with a limit of attempts.

It is the only door of the store with a password of its own: everybody else signs in through
Supabase Auth, which has its own limits. The count is per address and lives in the cache of the
process, like the ones of the public pages (`ventas.throttle`).
"""

from django.contrib import admin
from django.http import HttpResponse

from ventas.throttle import too_many

ATTEMPTS = 5
WINDOW_SECONDS = 15 * 60


def sign_in(request, extra_context=None):
    if request.method == "POST" and too_many(request, "admin", ATTEMPTS, WINDOW_SECONDS):
        return HttpResponse(
            "Demasiados intentos. Espera quince minutos y vuelve a entrar.",
            status=429,
            content_type="text/plain; charset=utf-8",
            headers={"Retry-After": str(WINDOW_SECONDS)},
        )
    return admin.site.login(request, extra_context)
