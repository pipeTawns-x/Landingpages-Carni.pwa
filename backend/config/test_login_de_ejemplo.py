"""The doors the example store opens for its sign-in service (config/login_de_ejemplo.py)."""

import base64
import hashlib
import hmac
import json
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import jwt
from django.core import mail
from django.http import Http404
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from config import login_de_ejemplo
from ventas.models import AccountPhone, LoyaltyCustomer

SECRET_BYTES = b"only-for-the-tests-of-the-sms-hook"
SECRET = "v1,whsec_" + base64.b64encode(SECRET_BYTES).decode()


def signed(body: bytes, *, secret=SECRET_BYTES, when=None, ident="msg_1"):
    """The headers of a Standard Webhooks call, as Supabase Auth signs them."""
    stamp = str(int(time.time() if when is None else when))
    digest = hmac.new(secret, f"{ident}.{stamp}.".encode() + body, hashlib.sha256).digest()
    return {
        "HTTP_WEBHOOK_ID": ident,
        "HTTP_WEBHOOK_TIMESTAMP": stamp,
        "HTTP_WEBHOOK_SIGNATURE": "v1," + base64.b64encode(digest).decode(),
    }


@override_settings(CARNI_SMS_SECRET=SECRET)
class SmsHookTests(SimpleTestCase):
    body = json.dumps(
        {"user": {"phone": ""}, "sms": {"otp": "482913", "phone": "524440000009"}}
    ).encode()

    def post(self, body, **headers):
        request = RequestFactory().post(
            "/_login/sms/", body, content_type="application/json", **headers
        )
        return login_de_ejemplo.sms(request)

    def test_a_signed_code_lands_in_the_mailbox_with_the_number(self):
        response = self.post(self.body, **signed(self.body))

        self.assertEqual(response.status_code, 200)
        [message] = mail.outbox
        self.assertEqual(message.subject, "SMS para 4440000009")
        self.assertIn("482913", message.body)

    def test_a_call_without_the_right_signature_sends_nothing(self):
        other = signed(self.body, secret=b"another-secret-that-is-not-the-one")
        changed = signed(b'{"sms":{}}')
        old = signed(self.body, when=time.time() - 3600)
        for headers in ({}, other, changed, old, {**signed(self.body), "HTTP_WEBHOOK_ID": "x"}):
            with self.subTest(headers=sorted(headers)):
                self.assertEqual(self.post(self.body, **headers).status_code, 401)
        self.assertEqual(mail.outbox, [])

    def test_a_malformed_stamp_or_secret_is_refused(self):
        headers = signed(self.body)
        self.assertEqual(
            self.post(self.body, **{**headers, "HTTP_WEBHOOK_TIMESTAMP": "²"}).status_code, 401
        )
        with override_settings(CARNI_SMS_SECRET="v1,whsec_abc"):
            self.assertEqual(self.post(self.body, **headers).status_code, 401)
        self.assertEqual(mail.outbox, [])


class _FakeLogin(BaseHTTPRequestHandler):
    seen = []
    answer = (200, {"ok": True})
    jump = None

    def _serve(self):
        length = int(self.headers.get("Content-Length") or 0)
        type(self).seen.append(
            (self.command, self.path, dict(self.headers), self.rfile.read(length))
        )
        status, data = type(self).answer
        payload = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-Supabase-Api-Version", "2024-01-01")
        self.send_header("Set-Cookie", "nothing=for-the-browser")
        self.send_header("Content-Length", str(len(payload)))
        if type(self).jump:
            self.send_header("Location", type(self).jump)
        self.end_headers()
        self.wfile.write(payload)

    do_GET = do_POST = do_PUT = _serve

    def log_message(self, *args):
        pass


class FakeLoginTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _FakeLogin)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        super().tearDownClass()

    def setUp(self):
        _FakeLogin.seen = []
        _FakeLogin.answer = (200, {"ok": True})


@override_settings(SUPABASE_JWT_SECRET="only-for-the-tests-of-the-sign-in-service")
class VerifiedAccountTests(FakeLoginTestCase):
    """Who proved a phone with the code of its SMS: the sign-in service is asked, never the page."""

    person = {
        "id": "00000000-0000-4000-8000-0000000000aa",
        "phone": "524441234567",
        "phone_confirmed_at": "2026-12-31T05:00:00Z",
        "user_metadata": {"full_name": "Felipe Mora"},
    }

    def ask(self, *people, url=None):
        _FakeLogin.answer = (200, {"users": list(people)})
        with override_settings(CARNI_LOGIN_SERVICE=url or self.url):
            return login_de_ejemplo.cuenta_verificada("4441234567")

    def test_it_finds_who_typed_the_code_with_a_key_that_lasts_a_minute(self):
        other = {**self.person, "id": str(uuid.uuid4()), "phone": "524440000009"}

        found = self.ask(other, self.person)

        self.assertEqual(found, (uuid.UUID(self.person["id"]), "Felipe Mora"))
        [(method, path, headers, _body)] = _FakeLogin.seen
        self.assertEqual((method, path.split("?")[0]), ("GET", "/admin/users"))
        claims = jwt.decode(
            headers["Authorization"].removeprefix("Bearer "),
            "only-for-the-tests-of-the-sign-in-service",
            algorithms=["HS256"],
            audience="authenticated",
        )
        self.assertEqual(claims["role"], "service_role")
        self.assertLessEqual(claims["exp"] - claims["iat"], 60)

    def test_a_phone_that_was_only_written_finds_nobody(self):
        written = {**self.person, "phone": "", "user_metadata": {"phone": "4441234567"}}
        waiting = {**self.person, "phone_confirmed_at": None}
        for person in (written, waiting):
            with self.subTest(person=person):
                self.assertIsNone(self.ask(person))

    def test_nobody_is_found_while_the_service_is_off(self):
        self.assertIsNone(self.ask(self.person, url="http://127.0.0.1:9"))


class ProxyTests(FakeLoginTestCase):
    def call(self, request, path, url=None):
        with override_settings(CARNI_LOGIN_SERVICE=url or self.url):
            return login_de_ejemplo.auth_v1(request, path)

    def test_it_passes_the_request_on_with_who_is_asking_and_no_cookies(self):
        request = RequestFactory().post(
            "/auth/v1/token?grant_type=password",
            b'{"email":"a@b.test"}',
            content_type="application/json",
            HTTP_AUTHORIZATION="Bearer key",
            HTTP_APIKEY="public",
            HTTP_COOKIE="sessionid=secret",
            HTTP_X_CARNI_CLIENT="1.2.3.4",
            REMOTE_ADDR="172.20.0.1",
        )

        response = self.call(request, "token")

        [(method, path, headers, body)] = _FakeLogin.seen
        sent = {name.lower(): value for name, value in headers.items()}
        self.assertEqual((method, path, body), ("POST", "/token?grant_type=password", request.body))
        self.assertEqual(sent["authorization"], "Bearer key")
        self.assertEqual(sent["apikey"], "public")
        # The client cannot choose the address its attempts are counted against.
        self.assertEqual(sent["x-carni-client"], "172.20.0.1")
        self.assertNotIn("cookie", sent)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content), {"ok": True})
        self.assertEqual(response["X-Supabase-Api-Version"], "2024-01-01")
        self.assertNotIn("Set-Cookie", response)

    def test_a_refusal_of_the_login_reaches_the_browser_as_it_is(self):
        _FakeLogin.answer = (403, {"code": "otp_expired"})

        response = self.call(RequestFactory().post("/auth/v1/verify"), "verify")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(json.loads(response.content), {"code": "otp_expired"})

    def test_each_door_takes_its_own_method(self):
        for path, method in (("verify", "get"), ("token", "put"), ("user", "post")):
            with self.subTest(path=path):
                request = getattr(RequestFactory(), method)(f"/auth/v1/{path}")
                self.assertEqual(self.call(request, path).status_code, 405)
        self.assertEqual(_FakeLogin.seen, [])

    def test_a_jump_of_the_login_is_not_followed(self):
        _FakeLogin.answer = (303, {"jump": True})
        _FakeLogin.jump = "/admin/users"
        self.addCleanup(setattr, _FakeLogin, "jump", None)

        response = self.call(RequestFactory().post("/auth/v1/verify"), "verify")

        self.assertEqual(response.status_code, 303)
        self.assertEqual([path for _method, path, *_ in _FakeLogin.seen], ["/verify"])

    def test_the_doors_of_the_administrator_stay_closed(self):
        for path in ("admin/users", "admin", "x/../admin/users", "invite"):
            with self.subTest(path=path), self.assertRaises(Http404):
                self.call(RequestFactory().get(f"/auth/v1/{path}"), path)
        self.assertEqual(_FakeLogin.seen, [])

    def test_with_the_login_off_it_says_so(self):
        response = self.call(RequestFactory().post("/auth/v1/otp"), "otp", url="http://127.0.0.1:1")

        self.assertEqual(response.status_code, 502)

    def test_a_confirmed_account_is_known_to_the_store_by_name_and_phone(self):
        account = uuid.uuid4()
        user = {
            "id": str(account),
            "phone": "524440000009",
            "phone_confirmed_at": "2026-12-31T00:00:00Z",
            "user_metadata": {"full_name": "Lucía Prado"},
        }
        _FakeLogin.answer = (200, {"access_token": "t", "user": user})

        self.call(RequestFactory().post("/auth/v1/verify"), "verify")
        self.call(RequestFactory().post("/auth/v1/verify"), "verify")

        self.assertEqual(LoyaltyCustomer.objects.get(pk=account).full_name, "Lucía Prado")
        self.assertEqual(AccountPhone.objects.get(pk=account).phone_masked, "********09")

    def test_an_account_without_a_verified_phone_is_not_written(self):
        user = {"id": str(uuid.uuid4()), "phone": "524440000009", "phone_confirmed_at": None}
        _FakeLogin.answer = (200, {"access_token": "t", "user": user})

        self.call(RequestFactory().post("/auth/v1/verify"), "verify")

        self.assertEqual(AccountPhone.objects.count(), 0)


class MailTemplateTests(SimpleTestCase):
    def get(self, name):
        return login_de_ejemplo.plantilla(RequestFactory().get("/_login/plantillas/x"), name)

    def test_it_serves_the_three_mails_and_nothing_else(self):
        for name in ("confirmation.html", "magic_link.html", "recovery.html"):
            with self.subTest(name=name):
                response = self.get(name)
                self.assertEqual(response.status_code, 200)
                self.assertIn("Carnicería El Señor de La Misericordia", response.content.decode())
        for name in ("../config.toml", "otra.html"):
            with self.subTest(name=name), self.assertRaises(Http404):
                self.get(name)

    def test_the_codes_are_written_in_the_mails_that_ask_for_one(self):
        for name in ("confirmation.html", "magic_link.html"):
            with self.subTest(name=name):
                html = self.get(name).content.decode()
                self.assertIn("{{ .Token }}", html)
                self.assertNotIn("ConfirmationURL", html)
