"""Views of the panel shell: the Supabase handoff, the review invite, the way out, the bridge
and the landing page."""

import logging
from decimal import Decimal
from functools import wraps

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.cache import add_never_cache_headers
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from inventory.forms import NUMBER
from panel import supabase_auth
from panel.access import (
    PANEL_SESSION_KEY,
    get_or_create_panel_user,
    get_or_create_panel_user_by_id,
    is_panel_admin,
    open_panel_session,
    panel_admin_required,
)
from panel.models import Profile, ReviewInvite, is_valid_landing_path
from ventas import domain, services
from ventas.models import PanelOrder
from ventas.negocio import HORARIO, NEGOCIO
from ventas.views.tablero import home

logger = logging.getLogger(__name__)

# The only field of the handoff form. It travels in the body of the POST: a
# token in a URL ends up in logs, browser history and Referer headers.
TOKEN_FIELD = "access_token"


def _refuse(reason: str, detail: str = "") -> HttpResponseForbidden:
    """Refuse a handoff without telling the browser why.

    The reason goes to the server log so that whoever runs the panel can find
    it; the response is the same for every reason, so it says nothing about what
    was wrong (an expired token, a customer account, a wrong origin...).
    """
    logger.warning("Panel handoff refused: %s%s.", reason, f" ({detail})" if detail else "")
    return HttpResponseForbidden(
        "No se pudo abrir la sesión del panel.", content_type="text/plain; charset=utf-8"
    )


# This view is the sign-in itself, so it cannot ask for a signed-in user or for
# Django's CSRF token: the form that posts to it lives on the store, another
# origin, which has no way to read a token from Django. What stands in for them:
# the origin must be on PANEL_ALLOWED_ORIGINS, and the body must carry a Supabase
# access token that passes every check. A forged request has neither.
@csrf_exempt
@require_POST
@sensitive_post_parameters(TOKEN_FIELD)
@never_cache
def sesion(request):
    """Open a panel session from the Supabase access token the store posts.

    Verifies the token, requires `profiles.role = 'admin'` for its user, maps
    that user to a Django one and logs it in. Every refusal answers the same
    403; the reason is only logged.
    """
    origin = request.headers.get("Origin")
    if origin not in settings.PANEL_ALLOWED_ORIGINS:
        return _refuse("origin", f"origin {(origin or '')[:100]!r}")

    if TOKEN_FIELD in request.GET:
        return _refuse("token_in_url")

    try:
        verified = supabase_auth.verify_access_token(request.POST.get(TOKEN_FIELD, ""))
    except supabase_auth.TokenRejected as rejection:
        return _refuse(rejection.reason)

    if not Profile.is_admin(verified.user_id):
        return _refuse("not_admin")

    user = get_or_create_panel_user(verified)
    if not user.is_active:
        # Panel access can also be revoked from here, by deactivating the user.
        return _refuse("inactive_user")

    open_panel_session(request, user)
    logger.info("Panel session opened for Supabase user %s.", verified.user_id)
    return redirect("panel:inicio")


def _mark_private(response):
    """Keep a response that belongs to an invite link out of caches, search engines and Referers.

    The link is the secret, and it is in the address of the page. `Referrer-Policy` is
    `strict-origin`, which sends the origin and never the path, so the token does not travel
    in a `Referer` header to the page that follows or to anything this one loads. It is not
    `no-referrer`, although that would keep even the origin back: with `no-referrer` a browser
    sends `Origin: null` on the form POST, Django refuses a null origin, and the button would
    never work (see "Panel session handoff" in backend/README.md).
    """
    response["Referrer-Policy"] = "strict-origin"
    response["X-Robots-Tag"] = "noindex, nofollow"
    add_never_cache_headers(response)
    return response


def _refuse_invite(request, reason, invite=None):
    """Answer a link that cannot be used: one page, one status, whatever the reason was.

    As with the handoff, the reason goes to the server log (never the token) and the browser
    cannot tell an unknown link from an expired, a revoked or a used up one.
    """
    detail = f" (invite {invite.pk})" if invite is not None else ""
    logger.warning("Review invite refused: %s%s.", reason, detail)
    return render(request, "panel/invitado_invalido.html", status=404)


def _show_invite(request, token):
    """Show the page that asks for a click. Nothing is opened, counted or created here."""
    invite = ReviewInvite.find(token)
    reason = "unknown" if invite is None else invite.refusal_reason()
    if reason:
        return _refuse_invite(request, reason, invite)
    return render(request, "panel/invitado.html", {"invite": invite})


def _redeem_invite(request, token):
    """Use the link: count the use and open the panel session of the user it is for.

    Everything happens in one transaction with the invite row locked, so the last use of a
    link goes to one person even when two click at once, and a failure while opening the
    session does not burn a use.
    """
    with transaction.atomic():
        invite = ReviewInvite.find(token, for_update=True)
        reason = "unknown" if invite is None else invite.refusal_reason()
        if reason:
            return _refuse_invite(request, reason, invite)

        # The same check the handoff makes, before anything is created or counted: a user who
        # lost the admin role after the invite was issued gets neither a use nor a Django user.
        if not Profile.is_admin(invite.supabase_user_id):
            return _refuse_invite(request, "not_admin", invite)

        user = get_or_create_panel_user_by_id(invite.supabase_user_id)
        if not user.is_active:
            # Panel access can be revoked by deactivating the user, link or no link.
            return _refuse_invite(request, "inactive_user", invite)

        invite.record_use()
        # Nothing the browser carried survives: not even a session of this same user, whose
        # key `login()` would keep. So whoever planted a key cannot keep it.
        request.session.flush()
        open_panel_session(request, user, invite=invite)

        # The model refuses a landing path that leaves the site, but a row can come from
        # elsewhere (SQL, bulk_create), so the redirect checks it again.
        landing = invite.landing_path
        if not is_valid_landing_path(landing):
            landing = reverse("panel:inicio")

    logger.info(
        "Review invite %s opened a panel session for Supabase user %s.",
        invite.pk,
        invite.supabase_user_id,
    )
    return redirect(landing)


def _only_with_review_invites(view):
    """Answer 404 to anything at all, whatever the method, unless review invites are on.

    It has to be the outermost wrapper of the view: a method check that ran first would answer
    405 and say that the route exists.
    """

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not settings.REVIEW_INVITES_ENABLED:
            raise Http404("Review invites are off.")
        return view(request, *args, **kwargs)

    return wrapper


# Like `sesion`, this view is a way in, so it cannot ask for a signed-in user. What stands in
# for one: a random token that is looked up by its hash and that expires, can be revoked and can
# run out of uses; Django's CSRF check on the POST; and the server-side validation of every step
# (the page that asks for the click never changes anything). It answers 404 unless the
# environment turns it on.
@_only_with_review_invites
@require_http_methods(["GET", "HEAD", "POST"])
def invitado(request, token):
    """The review invite: a link that opens the panel for a reviewer who has no password.

    A GET only shows a page with a button, and never opens a session: a chat or a mail
    scanner that opens the link for a preview must not be able to use it. The POST behind
    the button, which carries Django's CSRF token, validates the link again, counts the use
    and opens the same session the Supabase handoff opens. From then on the panel works as
    for any admin, reading the role of that user on every request, and the session ends with
    the invite if it is revoked or expires.

    With `REVIEW_INVITES_ENABLED` off, the route answers 404 as if it did not exist.
    """
    handler = _redeem_invite if request.method == "POST" else _show_invite
    return _mark_private(handler(request, token))


# The link as someone may type or paste it, without its closing slash. Django's own
# APPEND_SLASH redirect would do the same, but it also answers a redirect with the flag off,
# and a redirect says that the route exists. A route of its own lets the flag answer first.
@_only_with_review_invites
def invitado_sin_barra(request, token):
    """Send the link without its closing slash to the one with it. A 404 with the flag off."""
    return _mark_private(redirect(request.get_full_path(force_append_slash=True), permanent=True))


# Not behind `panel_admin_required` on purpose: whoever has a session has to be
# able to end it, including an admin whose role was just taken away. A POST with
# Django's CSRF check, so another site cannot sign anyone out.
@never_cache
@require_POST
def salir(request):
    """End the session and send the person to the store login.

    The store's existing exit handler consumes `salir=1` and signs out of
    Supabase before initializing authentication. Django closes its session here.
    """
    supabase_user_id = request.session.get(PANEL_SESSION_KEY)
    logout(request)
    if supabase_user_id:
        logger.info("Panel session closed for Supabase user %s.", supabase_user_id)
    # Don Carlos lowers the shutter first; the goodbye page forwards to /acceso/?salir=1.
    return redirect("ventas:despedida")


@never_cache
@require_safe
def acceso(request):
    """The bridge anonymous visitors land on: the sign-in lives in the store.

    Whoever is already a panel admin goes straight in. Everyone else is sent to
    the store login, which hands the session over once Supabase has signed them
    in.
    """
    if is_panel_admin(request):
        return redirect("panel:inicio")
    return redirect(settings.STORE_LOGIN_URL)


@panel_admin_required
def inicio(request):
    """Landing page of the panel: the dashboard with the metrics of the store.

    The page belongs to `ventas`, which owns the door to the database functions that compute
    the metrics (`ventas.views.tablero.home`).
    """
    return home(request)


@panel_admin_required
@require_safe
def mas(request):
    """The "Más" page of the phone layout: the sections that do not fit in the tab bar.

    The tab bar has room for five entries, so Clientes, Ajustes and the
    sign-out live on a page of their own instead of in a drawer.
    """
    return render(request, "panel/mas.html")


# The two products of the panel that are not built yet (Eduardo: "tenemos BuildAds y ProductAds,
# nada más"). They share one page that says so; there is no "Publicidad" section.
IN_DEVELOPMENT = {
    "buildads": "BuildAds",
    "productads": "ProductAds",
}


def _in_development(request, slug):
    return render(request, "panel/proximamente.html", {"product": IN_DEVELOPMENT[slug]})


@panel_admin_required
@require_safe
def buildads(request):
    """BuildAds: a page that says it is under development."""
    return _in_development(request, "buildads")


@panel_admin_required
@require_safe
def productads(request):
    """ProductAds: a page that says it is under development."""
    return _in_development(request, "productads")


@panel_admin_required
@require_safe
def entregas(request):
    """Entregas: the paid orders that have not left the store, by how they leave."""
    from panel import views_secciones

    return views_secciones.entregas(request)


@panel_admin_required
@require_safe
def inventario(request):
    """Inventario: the real stock, the ledger check of rule 4 and the history."""
    from panel import views_inventario

    return views_inventario.inventario(request)


CUSTOMERS_PER_PAGE = 20


def _customers():
    """Group the orders of the mirror by customer, the one with the newest order first.

    A customer is a name and a phone as the order carries them (a counter sale has no account to
    point to). Every order counts; a cancelled one adds no money. The orders are read newest
    first, so the first one seen for a customer is the one the list links to.
    """
    grouped = {}
    rows = PanelOrder.objects.order_by("-created_at").values_list(
        "order_id", "customer_name", "customer_phone", "total_mxn", "created_at", "status"
    )
    for order_id, name, phone, total, created_at, status in rows:
        key = ((name or "").strip(), (phone or "").strip())
        customer = grouped.get(key)
        if customer is None:
            customer = grouped[key] = {
                "name": key[0] or "Sin nombre",
                "phone": key[1],
                "orders": 0,
                "total_mxn": Decimal("0.00"),
                "last_order_at": created_at,
                "last_order_id": order_id,
            }
        customer["orders"] += 1
        if status != "cancelled":
            customer["total_mxn"] += total
    return list(grouped.values())


@panel_admin_required
@require_safe
def clientes(request):
    """A basic list of the customers with their orders, built from the orders of the panel."""
    page = Paginator(_customers(), CUSTOMERS_PER_PAGE).get_page(request.GET.get("page"))
    return render(request, "panel/clientes.html", {"page_obj": page})


class ManualRateForm(forms.Form):
    """The rate the owner types. The function of the store checks the range again."""

    rate = forms.DecimalField(
        label="MXN por cada USD",
        max_digits=8,
        decimal_places=4,
        widget=forms.NumberInput(
            attrs={"class": NUMBER, "step": "0.0001", "inputmode": "decimal", "min": "0"}
        ),
        error_messages={
            "required": "El tipo de cambio es obligatorio.",
            "invalid": "Escribe un número, por ejemplo 18.50.",
            "max_digits": "Escribe un tipo de cambio de hasta 4 enteros y 4 decimales.",
            "max_decimal_places": "Usa como máximo 4 decimales.",
            "max_whole_digits": "Escribe un tipo de cambio de hasta 4 enteros y 4 decimales.",
        },
    )

    def clean_rate(self):
        rate = self.cleaned_data["rate"]
        if rate <= 0:
            raise forms.ValidationError("El tipo de cambio debe ser mayor que cero.")
        if rate > 1000:
            raise forms.ValidationError("El tipo de cambio no puede pasar de 1,000.")
        return rate


def _current_fx(request):
    """The rate in force, or None with a message when the database cannot say."""
    try:
        return services.get_gateway().current_fx()
    except services.GatewayError as error:
        messages.error(request, domain.message_for(error.code))
    except services.GatewayUnavailable:
        messages.error(request, domain.UNAVAILABLE_MESSAGE)
    return None


# Whether something calls `ventas.fx_refresh.refresh_automatic_rate`. Nothing does yet: the public
# source waits for the owner's OK. While it is False, Ajustes says plainly that the rate is typed
# by hand; flip it in the same change that schedules the refresh.
AUTOMATIC_FX_CONNECTED = False


@panel_admin_required
@require_http_methods(["GET", "HEAD", "POST"])
def ajustes(request):
    """The basic settings of the store: its data (read-only) and the exchange rate.

    Saving the rate is a POST with Django's CSRF token that calls `set_manual_fx_rate` through
    the gateway, then redirects (POST/redirect/GET) with a success message.
    """
    form = ManualRateForm(request.POST if request.method == "POST" else None)
    if form.is_bound and form.is_valid():
        try:
            services.get_gateway().set_manual_fx_rate(
                form.cleaned_data["rate"], staff_ref=request.session.get(PANEL_SESSION_KEY)
            )
        except services.GatewayError as error:
            messages.error(request, domain.message_for(error.code))
        except services.GatewayUnavailable:
            messages.error(request, domain.UNAVAILABLE_MESSAGE)
        else:
            messages.success(request, "Tipo de cambio actualizado.")
            return redirect("panel:ajustes")
    context = {
        "negocio": NEGOCIO,
        "horario": HORARIO,
        "fx": _current_fx(request),
        "fx_automatic_connected": AUTOMATIC_FX_CONNECTED,
        "form": form,
    }
    return render(request, "panel/ajustes.html", context)
