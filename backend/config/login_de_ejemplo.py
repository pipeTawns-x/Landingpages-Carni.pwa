"""The doors the example store opens for its sign-in service (.devcontainer/docker-compose.yml).

Only config.urls_preview uses this module. The published store has none of it: there the browser
talks to Supabase directly and Supabase sends the mails and the text messages.

- `auth_v1` passes `/auth/v1/` on to Supabase Auth, which publishes no port of its own.
- `plantilla` serves the mails of supabase/templates, which Supabase Auth asks for over HTTP.
- `sms` is its Send SMS Hook: nothing is sent, the code goes to the mailbox of this computer.

It also answers who proved a phone (`cuenta_verificada`), which has no address of its own.
"""

import base64
import hashlib
import hmac
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

import jwt
from django.conf import settings
from django.core.mail import send_mail
from django.db import connection, models, transaction
from django.http import Http404, HttpResponse, HttpResponseNotAllowed, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from panel.models import Profile
from ventas.models import AccountPhone, LoyaltyCustomer

logger = logging.getLogger("config.login_de_ejemplo")

TEMPLATES = ("confirmation.html", "magic_link.html", "recovery.html")
# Only what a person signing in needs: the doors of the administrator stay closed.
OPEN_PATHS = {
    **dict.fromkeys(("signup", "token", "verify", "otp", "resend", "recover", "logout"), ("POST",)),
    "user": ("GET", "PUT"),
    "health": ("GET",),
}
SENT_ON = ("Content-Type", "Authorization", "apikey", "x-client-info", "x-supabase-api-version")
TIMEOUT_SECONDS = 15
# Standard Webhooks: a call older than this is not taken again.
SMS_TOLERANCE_SECONDS = 300


class _NoJumps(urllib.request.HTTPRedirectHandler):
    """An answer that sends elsewhere goes back to the browser: this server does not follow it."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_service = urllib.request.build_opener(_NoJumps)


@csrf_exempt
def auth_v1(request, resto):
    """Pass the request on to Supabase Auth and hand its answer back.

    No cookie goes either way: Supabase Auth speaks with keys in the headers. The address its
    limits count against is the one this server saw, never what the client writes.
    """
    if resto not in OPEN_PATHS:
        raise Http404
    if request.method not in OPEN_PATHS[resto]:
        return HttpResponseNotAllowed(OPEN_PATHS[resto])
    query = request.META.get("QUERY_STRING", "")
    url = f"{settings.CARNI_LOGIN_SERVICE}/{urllib.parse.quote(resto)}"
    headers = {name: request.headers[name] for name in SENT_ON if name in request.headers}
    headers["X-Carni-Client"] = request.META.get("REMOTE_ADDR", "")
    call = urllib.request.Request(  # noqa: S310 - the address comes from the settings
        f"{url}?{query}" if query else url,
        data=request.body if request.method != "GET" else None,
        headers=headers,
        method=request.method,
    )
    try:
        with _service.open(call, timeout=TIMEOUT_SECONDS) as answer:
            status, body, sent = answer.status, answer.read(), answer.headers
    except urllib.error.HTTPError as refusal:
        status, body, sent = refusal.code, refusal.read(), refusal.headers
    except (urllib.error.URLError, TimeoutError, OSError):
        logger.warning("The sign-in service does not answer.")
        return JsonResponse({"msg": "The sign-in service is off."}, status=502)
    if status == 200:
        _remember(body)
    response = HttpResponse(body, status=status, content_type=sent.get("Content-Type"))
    if sent.get("X-Supabase-Api-Version"):
        response["X-Supabase-Api-Version"] = sent["X-Supabase-Api-Version"]
    response["Cache-Control"] = "no-store"
    return response


def _remember(body):
    """Write the name and the masked phone of an account whose phone is verified.

    In the published store a trigger of Supabase writes them; the example database has none.
    """
    try:
        answer = json.loads(body)
        user = answer.get("user", answer)
        if not user.get("phone_confirmed_at"):
            return
        account, phone = uuid.UUID(user["id"]), str(user["phone"])
        name = str((user.get("user_metadata") or {}).get("full_name", ""))[:120]
    except (ValueError, TypeError, KeyError, AttributeError):
        return
    with transaction.atomic():
        if not Profile.objects.filter(pk=account).exists():
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO profiles (id, role) VALUES (%s, %s)", [account.hex, "customer"]
                )
        # The mirrors of Supabase refuse `save()`; the example database stands in for it.
        if not LoyaltyCustomer.objects.filter(pk=account).exists():
            row = LoyaltyCustomer(user_id=account, full_name=name, points=0)
            models.Model.save(row, force_insert=True)
        if not AccountPhone.objects.filter(pk=account).exists():
            row = AccountPhone(account_id=account, phone_masked=f"********{phone[-2:]}")
            models.Model.save(row, force_insert=True)


def cuenta_verificada(phone: str) -> tuple[uuid.UUID, str] | None:
    """The account that typed the code sent to `phone` (ten digits) and its name, or None.

    The published store asks Postgres (`public.find_verified_account_by_phone`). Here the accounts
    live with Supabase Auth, which lists them only to its administrator: the key is made for this
    call, lasts a minute and never reaches the browser.
    """
    now = int(time.time())
    key = jwt.encode(
        {"role": "service_role", "aud": "authenticated", "iat": now, "exp": now + 60},
        settings.SUPABASE_JWT_SECRET,
        algorithm="HS256",
    )
    call = urllib.request.Request(  # noqa: S310 - the address comes from the settings
        f"{settings.CARNI_LOGIN_SERVICE}/admin/users?per_page=1000",
        headers={"Authorization": f"Bearer {key}"},
    )
    try:
        with _service.open(call, timeout=TIMEOUT_SECONDS) as answer:
            people = json.loads(answer.read())["users"]
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError):
        logger.warning("The sign-in service did not list its accounts.")
        return None
    for person in people:
        if person.get("phone") == f"52{phone}" and person.get("phone_confirmed_at"):
            name = (person.get("user_metadata") or {}).get("full_name") or ""
            return uuid.UUID(person["id"]), str(name)
    return None


@require_GET
def plantilla(request, nombre):
    """One of the mails of supabase/templates, as it is written there."""
    if nombre not in TEMPLATES:
        raise Http404
    path = settings.BASE_DIR.parent / "supabase" / "templates" / nombre
    return HttpResponse(path.read_text(encoding="utf-8"), content_type="text/html; charset=utf-8")


@csrf_exempt
@require_POST
def sms(request):
    """The Send SMS Hook: leave the code in the mailbox instead of sending a text message.

    Only a call signed with the secret of this computer is taken (Standard Webhooks, the form
    Supabase Auth signs its hooks with).
    """
    if not _signed_by_supabase(request):
        return JsonResponse({"msg": "Signature refused."}, status=401)
    try:
        payload = json.loads(request.body)
        code = str(payload["sms"]["otp"])
        user = payload.get("user") or {}
        phone = payload["sms"].get("phone") or user.get("new_phone") or user["phone"]
        number = str(phone).removeprefix("+")[-10:]
    except (ValueError, TypeError, KeyError, AttributeError):
        return JsonResponse({"msg": "Unreadable message."}, status=400)
    send_mail(
        f"SMS para {number}",
        f"Tu código de la carnicería es {code}. Vence en 10 minutos.",
        "sms@carni.test",
        [f"{number}@sms.carni.test"],
    )
    return JsonResponse({})


def _signed_by_supabase(request) -> bool:
    ident = request.headers.get("webhook-id", "")
    stamp = request.headers.get("webhook-timestamp", "")
    given = request.headers.get("webhook-signature", "")
    try:
        age = abs(time.time() - int(stamp))
        secret = base64.b64decode(settings.CARNI_SMS_SECRET.removeprefix("v1,whsec_"))
    except ValueError:  # neither a moment nor a key
        return False
    if not (ident and given and secret) or age > SMS_TOLERANCE_SECONDS:
        return False
    signed = f"{ident}.{stamp}.".encode() + request.body
    expected = "v1," + base64.b64encode(hmac.new(secret, signed, hashlib.sha256).digest()).decode()
    return any(hmac.compare_digest(expected.encode(), one.encode()) for one in given.split())
