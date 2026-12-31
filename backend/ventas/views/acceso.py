"""Sign in and sign up: the real accessweb.html, painted by Django (ventas:acceso)."""

import base64
import json
import logging

from django.conf import settings
from django.shortcuts import render
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from cuentas.bloqueo import SUSPENDED
from ventas.views.comun import moved_to

logger = logging.getLogger("ventas.acceso")

accessweb_html = moved_to("ventas:acceso")


def _jwt_role(key):
    """The `role` claim of a legacy JWT-shaped key, or "" when the key is not one."""
    parts = key.split(".")
    if len(parts) != 3:
        return ""
    try:
        payload = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    except (ValueError, TypeError):
        return ""
    return payload.get("role", "") if isinstance(payload, dict) else ""


def publishable_key():
    """The publishable key, or "" when the slot holds a key that must never reach a page.

    A secret key (`sb_secret_...`) or a legacy JWT whose role is not `anon` (the service-role
    key) pasted in the wrong variable would skip RLS for everyone who opens the page, so it counts
    as "not configured" (F-35). Django holds no master key to compare with: the key is judged by
    its own shape.
    """
    key = settings.SUPABASE_PUBLISHABLE_KEY
    role = _jwt_role(key)
    if key.startswith("sb_secret_") or (role and role != "anon"):
        logger.error("SUPABASE_PUBLISHABLE_KEY holds a secret key; the sign-in page stays off")
        return ""
    return key


@never_cache
@require_safe
def acceso(request):
    """One page to sign in and to create an account.

    Supabase Auth does the signing in, from the browser (static/tienda/acceso.js). The page only
    receives the public values it needs: the project URL, the publishable key and, when codes are
    on, the Turnstile site key and whether SMS can be sent. Whoever loads
    `?salir=1` (the panel sends people there after closing its session) is signed out of Supabase
    too. Without the publishable key the page cannot work, so it says so with a 503.
    """
    key = publishable_key()
    # The sample store passes /auth/v1/ to its own sign-in service, so the browser asks the very
    # address it is visiting (127.0.0.1, localhost or a tunnel name), as the CSP 'self' requires.
    supabase_url = (
        f"{request.scheme}://{request.get_host()}"
        if settings.CARNI_LOGIN_SERVICE
        else settings.SUPABASE_URL
    )
    context = {
        "configurado": bool(key),
        "supabase_url": supabase_url,
        "supabase_key": key,
        "captcha_key": settings.TURNSTILE_SITE_KEY,
        "sms": settings.SMS_CODES,
        "buzon": settings.CARNI_BUZON,
        "supabase_js": static("tienda/vendor/supabase-js.mjs"),
        "sesion_url": reverse("panel:sesion"),
        "cuenta_url": reverse("api:sesion"),
        "panel_url": reverse("panel:inicio"),
        "tienda_url": reverse("ventas:catalogo"),
        "salir": request.GET.get("salir") == "1",
        "suspendida": SUSPENDED if request.GET.get("suspendida") == "1" else "",
        "admin": request.GET.get("admin") == "true",
    }
    return render(request, "ventas/acceso.html", context, status=200 if key else 503)


@never_cache
@require_safe
def despedida(request):
    """The goodbye page after closing a session: Don Carlos closes the shop, CSS only.

    It forwards to `/acceso/?salir=1` itself (meta refresh and a link), so the Supabase session
    is still signed out there.
    """
    return render(request, "ventas/tienda/despedida.html")
