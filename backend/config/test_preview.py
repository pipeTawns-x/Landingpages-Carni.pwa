"""Tests of the preview settings and of its routes (config.settings_preview, config.urls_preview).

The settings are loaded in a child process: importing them here would run their module code inside
the test process, which already runs on config.settings_test.
"""

import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock, skipIf
from urllib.parse import urlsplit

from django.conf import settings
from django.core.management import call_command
from django.http import Http404, HttpResponse
from django.test import Client, RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import NoReverseMatch, get_resolver, reverse

from config import urls as real_urls
from config.urls_preview import LoopbackOnlyMiddleware, PreviewGateway
from panel.access import PANEL_SESSION_KEY
from panel.management.commands.preview_seed import PREVIEW_ADMIN_ID

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent

# What the child process prints once the preview settings are loaded.
REPORT = """
import io
import json
import os
import tempfile
from pathlib import Path

import django
import dotenv
from django.conf import settings
django.setup()
# A .env file the child is told to load: with loading disabled, nothing reaches the environment.
probe = Path(tempfile.mkdtemp(prefix="carni-dotenv-probe-")) / ".env"
probe.write_text("CARNI_DOTENV_PROBE=loaded\\n")
loaded = dotenv.load_dotenv(probe)
probe.unlink()
probe.parent.rmdir()
db_dir = Path(settings.DATABASES["default"]["NAME"]).parent
secret_file = db_dir / "webhook-secret"
import contextlib
try:
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        stripe_key = settings.STRIPE_SECRET_KEY
except Exception as error:
    stripe_key = f"error: {type(error).__name__}"
secret_mode = oct(secret_file.stat().st_mode & 0o777) if secret_file.exists() else None
try:
    secret_matches = secret_file.exists() and (
        secret_file.read_text().strip() == settings.STRIPE_WEBHOOK_SECRET.strip()
    )
except Exception:
    secret_matches = False
try:
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        import config.urls_preview  # noqa: F401
    from ventas.payments import gateway as payment_gateway
    provider = type(payment_gateway.get_provider()).__name__
except Exception as error:
    provider = f"error: {type(error).__name__}"
print(json.dumps({
    "debug": settings.DEBUG,
    "login": settings.CARNI_LOGIN_SERVICE,
    "sms": settings.SMS_CODES,
    "captcha_key": settings.TURNSTILE_SITE_KEY,
    "buzon": settings.CARNI_BUZON,
    "jwt_secret": settings.SUPABASE_JWT_SECRET,
    "login_routes": sum(
        str(entry.pattern).startswith(("auth/v1/", "_login/"))
        for entry in __import__("config.urls_preview").urls_preview.urlpatterns
    ),
    "allowed_hosts": settings.ALLOWED_HOSTS,
    "engine": settings.DATABASES["default"]["ENGINE"],
    "name": str(settings.DATABASES["default"]["NAME"]),
    "root_urlconf": settings.ROOT_URLCONF,
    "supabase_url": settings.SUPABASE_URL,
    "publishable_key": settings.SUPABASE_PUBLISHABLE_KEY,
    "secret_key": settings.SECRET_KEY,
    "preview": settings.CARNI_PREVIEW,
    "dotenv_loaded": loaded,
    "dotenv_probe": os.environ.get("CARNI_DOTENV_PROBE"),
    "db_dir_mode": oct(db_dir.stat().st_mode & 0o777),
    "review_invites": settings.REVIEW_INVITES_ENABLED,
    "session_cookie": settings.SESSION_COOKIE_NAME,
    "csrf_cookie": settings.CSRF_COOKIE_NAME,
    "store_origin": settings.STORE_ORIGIN,
    "first_middleware": settings.MIDDLEWARE[0],
    "stripe_secret_key": stripe_key,
    "webhook_secret_mode": secret_mode,
    "webhook_secret_matches_file": secret_matches,
    "provider": provider,
}))
"""


def load_preview_settings(**env):
    """Import config.settings_preview in a child process and return (exit code, output).

    The child starts from a clean environment: no RENDER, no shell secrets, a database file in a
    temporary directory removed afterwards, unless a keyword overrides one of them.
    """
    with tempfile.TemporaryDirectory(prefix="carni-preview-test-") as scratch:
        child_env = {
            "PATH": os.environ.get("PATH", ""),
            "DJANGO_SETTINGS_MODULE": "config.settings_preview",
            "CARNI_PREVIEW_DB": str(Path(scratch) / "preview.sqlite3"),
            **env,
        }
        result = subprocess.run(  # noqa: S603
            [sys.executable, "-c", REPORT],
            cwd=BACKEND_DIR,
            env=child_env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    if result.returncode == 0:
        # The report is the last line; the preview may log warnings before it.
        return 0, result.stdout.strip().splitlines()[-1]
    return result.returncode, result.stdout + result.stderr


class PreviewSettingsTests(SimpleTestCase):
    def test_settings_refuse_to_load_when_render_is_set(self):
        code, output = load_preview_settings(RENDER="true")

        self.assertNotEqual(code, 0)
        self.assertIn("RENDER", output)

    def test_settings_refuse_a_database_inside_the_repository(self):
        code, output = load_preview_settings(CARNI_PREVIEW_DB=str(BACKEND_DIR / "preview.sqlite3"))

        self.assertNotEqual(code, 0)
        self.assertIn("outside the repository", output)

    def test_settings_refuse_a_relative_database_path(self):
        code, output = load_preview_settings(CARNI_PREVIEW_DB="preview.sqlite3")

        self.assertNotEqual(code, 0)
        self.assertIn("absolute", output)

    def test_settings_refuse_an_in_memory_database(self):
        code, output = load_preview_settings(CARNI_PREVIEW_DB=":memory:")

        self.assertNotEqual(code, 0)
        self.assertIn("absolute", output)

    def test_settings_use_a_sqlite_file_outside_the_repository(self):
        code, output = load_preview_settings()

        self.assertEqual(code, 0, output)
        loaded = json.loads(output)
        self.assertEqual(loaded["engine"], "django.db.backends.sqlite3")
        name = Path(loaded["name"])
        self.assertTrue(name.is_absolute())
        self.assertFalse(name.resolve().is_relative_to(REPO_ROOT.resolve()))

    def test_allowed_hosts_are_only_the_loopback_names(self):
        code, output = load_preview_settings(DJANGO_ALLOWED_HOSTS="carni.example.com")

        self.assertEqual(code, 0, output)
        self.assertEqual(
            json.loads(output)["allowed_hosts"], ["127.0.0.1", "localhost", ".localhost"]
        )

    def test_settings_turn_on_debug_the_preview_flag_and_their_own_routes(self):
        code, output = load_preview_settings(DJANGO_DEBUG="False")

        self.assertEqual(code, 0, output)
        loaded = json.loads(output)
        self.assertTrue(loaded["debug"])
        self.assertTrue(loaded["preview"])
        self.assertEqual(loaded["root_urlconf"], "config.urls_preview")

    def test_settings_ignore_supabase_values_and_secrets_from_the_shell(self):
        code, output = load_preview_settings(
            SUPABASE_URL="https://real-project.supabase.co",
            SUPABASE_PUBLISHABLE_KEY="shell-publishable",
            DJANGO_SECRET_KEY="shell-secret",
        )

        self.assertEqual(code, 0, output)
        loaded = json.loads(output)
        self.assertEqual(loaded["supabase_url"], "http://supabase.test")
        self.assertNotIn("shell", loaded["publishable_key"])
        self.assertNotEqual(loaded["secret_key"], "shell-secret")

    def test_the_secret_key_is_random_and_ignores_the_shell(self):
        shell = {"DJANGO_SECRET_KEY": "shell-secret", "CARNI_PREVIEW_SECRET_KEY": "shell-secret"}
        first = json.loads(load_preview_settings(**shell)[1])["secret_key"]
        second = json.loads(load_preview_settings(**shell)[1])["secret_key"]

        self.assertNotEqual(first, "shell-secret")
        self.assertNotEqual(first, second)
        self.assertGreaterEqual(len(first), 50)

    def test_backend_env_is_never_loaded(self):
        code, output = load_preview_settings()

        self.assertEqual(code, 0, output)
        loaded = json.loads(output)
        self.assertFalse(loaded["dotenv_loaded"])
        self.assertIsNone(loaded["dotenv_probe"])

    def test_the_database_directory_is_created_private(self):
        with tempfile.TemporaryDirectory(prefix="carni-preview-test-") as scratch:
            code, output = load_preview_settings(
                CARNI_PREVIEW_DB=str(Path(scratch) / "new" / "preview.sqlite3")
            )

        self.assertEqual(code, 0, output)
        self.assertEqual(json.loads(output)["db_dir_mode"], "0o700")

    def test_settings_refuse_a_directory_others_can_read(self):
        with tempfile.TemporaryDirectory(prefix="carni-preview-test-") as scratch:
            shared = Path(scratch) / "shared"
            shared.mkdir()
            shared.chmod(0o755)
            code, output = load_preview_settings(CARNI_PREVIEW_DB=str(shared / "preview.sqlite3"))

        self.assertNotEqual(code, 0)
        self.assertIn("0o700", output)

    @skipIf(os.getuid() == 0, "root owns /usr/bin, so it is not another user's directory")
    def test_settings_refuse_a_directory_of_another_user(self):
        code, output = load_preview_settings(CARNI_PREVIEW_DB="/usr/bin/preview.sqlite3")

        self.assertNotEqual(code, 0)
        self.assertIn("owned by", output)

    def test_review_invites_are_on_with_their_own_cookie_names(self):
        code, output = load_preview_settings()

        self.assertEqual(code, 0, output)
        loaded = json.loads(output)
        self.assertTrue(loaded["review_invites"])
        self.assertEqual(loaded["session_cookie"], "carni_preview_sessionid")
        self.assertEqual(loaded["csrf_cookie"], "carni_preview_csrftoken")

    def test_the_store_origin_is_the_preview_itself(self):
        code, output = load_preview_settings()

        self.assertEqual(code, 0, output)
        self.assertEqual(json.loads(output)["store_origin"], "http://127.0.0.1:8000")

    def test_the_store_origin_follows_the_preview_port(self):
        code, output = load_preview_settings(CARNI_PREVIEW_PORT="8010")

        self.assertEqual(code, 0, output)
        self.assertEqual(json.loads(output)["store_origin"], "http://127.0.0.1:8010")

    def test_the_card_payment_uses_the_no_network_provider_and_a_private_secret(self):
        code, output = load_preview_settings()

        self.assertEqual(code, 0, output)
        loaded = json.loads(output)
        self.assertRegex(loaded["stripe_secret_key"], r"^preview-[0-9a-f]{16}$")
        self.assertEqual(loaded["provider"], "PreviewProvider")
        self.assertEqual(loaded["webhook_secret_mode"], "0o600")
        self.assertTrue(loaded["webhook_secret_matches_file"])

    def test_with_a_test_key_the_payment_goes_through_stripe(self):
        code, output = load_preview_settings(
            CARNI_STRIPE_KEY="sk_test_invented", CARNI_STRIPE_WEBHOOK_SECRET="whsec_invented"
        )

        self.assertEqual(code, 0, output)
        loaded = json.loads(output)
        self.assertEqual(loaded["provider"], "StripeGateway")
        self.assertEqual(loaded["stripe_secret_key"], "sk_test_invented")

    def test_a_live_key_or_a_key_without_its_webhook_stops_the_start_and_is_not_printed(self):
        for env in (
            {"CARNI_STRIPE_KEY": "sk_live_invented", "CARNI_STRIPE_WEBHOOK_SECRET": "whsec_x"},
            {"CARNI_STRIPE_KEY": "sk_test_invented"},
        ):
            with self.subTest(env=sorted(env)):
                code, output = load_preview_settings(**env)

                self.assertNotEqual(code, 0)
                self.assertIn("CARNI_STRIPE", output)
                self.assertNotIn("_invented", output)

    def test_a_preview_port_that_is_not_a_number_is_refused(self):
        code, output = load_preview_settings(CARNI_PREVIEW_PORT="8010/evil")

        self.assertNotEqual(code, 0)
        self.assertIn("CARNI_PREVIEW_PORT", output)

    def test_the_loopback_guard_is_the_first_middleware(self):
        code, output = load_preview_settings()

        self.assertEqual(code, 0, output)
        self.assertEqual(
            json.loads(output)["first_middleware"], "config.urls_preview.LoopbackOnlyMiddleware"
        )


class SignInServiceSettingsTests(SimpleTestCase):
    """What changes when .devcontainer/docker-compose.yml gives the store its sign-in service."""

    def load(self, **env):
        with tempfile.TemporaryDirectory(prefix="carni-llaves-test-") as keys:
            (Path(keys) / "jwt").write_text("a-shared-secret-only-for-this-test-0123456789")
            (Path(keys) / "sms").write_text("v1,whsec_b25seS1mb3ItdGhpcy10ZXN0LTAxMjM0NTY3ODk=")
            code, output = load_preview_settings(
                CARNI_LOGIN_SERVICE="http://login:9999", CARNI_LLAVES=keys, **env
            )
        self.assertEqual(code, 0, output)
        return json.loads(output)

    def test_it_takes_the_keys_of_this_computer_and_opens_its_doors(self):
        loaded = self.load(CARNI_PREVIEW_PORT="8051", CARNI_BUZON_PUERTO="8026")

        self.assertEqual(loaded["login"], "http://login:9999")
        self.assertEqual(loaded["supabase_url"], "http://127.0.0.1:8051")
        self.assertEqual(loaded["jwt_secret"], "a-shared-secret-only-for-this-test-0123456789")
        self.assertEqual(loaded["login_routes"], 3)
        self.assertTrue(loaded["sms"])
        self.assertEqual(loaded["buzon"], "http://127.0.0.1:8026")
        self.assertEqual(loaded["captcha_key"], "1x00000000000000000000AA")
        self.assertIn("host.docker.internal", loaded["allowed_hosts"])

    def test_with_twilio_no_mailbox_is_named_for_the_text_messages(self):
        self.assertEqual(self.load(CARNI_SMS="twilio")["buzon"], "")

    def test_without_the_service_nothing_of_it_is_on(self):
        for env in ({}, {"CARNI_LOGIN_SERVICE": "http://login:9999", "CARNI_LLAVES": "/no/keys"}):
            with self.subTest(env=sorted(env)):
                code, output = load_preview_settings(**env)

                self.assertEqual(code, 0, output)
                loaded = json.loads(output)
                self.assertEqual(
                    (loaded["login"], loaded["sms"], loaded["login_routes"]), ("", False, 0)
                )
                self.assertNotIn("host.docker.internal", loaded["allowed_hosts"])


class RealRoutesTests(SimpleTestCase):
    def test_the_real_routes_have_no_preview_entry(self):
        with self.assertRaises(NoReverseMatch):
            reverse("preview_enter")

    def test_the_preview_entry_path_is_not_found_with_the_real_routes(self):
        response = self.client.get("/preview/enter/")

        self.assertEqual(response.status_code, 404)

    def test_the_preview_routes_keep_every_real_route(self):
        preview = get_resolver("config.urls_preview")
        real_names = {
            name for name in get_resolver(real_urls).reverse_dict if isinstance(name, str)
        }

        for name in real_names:
            self.assertIn(name, preview.reverse_dict, name)


class PreviewRoutesTests(SimpleTestCase):
    @override_settings(ROOT_URLCONF="config.urls_preview")
    def test_the_old_preview_entry_no_longer_exists(self):
        with self.assertRaises(NoReverseMatch):
            reverse("preview_enter")
        self.assertEqual(self.client.get("/preview/enter/").status_code, 404)


class LoopbackOnlyMiddlewareTests(SimpleTestCase):
    def setUp(self):
        self.middleware = LoopbackOnlyMiddleware(lambda request: HttpResponse("ok"))

    def test_a_request_from_another_address_gets_404(self):
        request = RequestFactory().get("/panel/", REMOTE_ADDR="203.0.113.5")

        with self.assertRaises(Http404):
            self.middleware(request)

    def test_requests_from_loopback_pass(self):
        for address in ("127.0.0.1", "::1"):
            with self.subTest(address=address):
                request = RequestFactory().get("/panel/", REMOTE_ADDR=address)
                self.assertEqual(self.middleware(request).content, b"ok")


@override_settings(
    ROOT_URLCONF="config.urls_preview", CARNI_PREVIEW=True, REVIEW_INVITES_ENABLED=True
)
class PreviewInviteTests(TestCase):
    def setUp(self):
        call_command("preview_seed", verbosity=0)
        patcher = mock.patch("ventas.services.get_gateway", return_value=PreviewGateway())
        patcher.start()
        self.addCleanup(patcher.stop)
        out = io.StringIO()
        call_command(
            "issue_review_invite",
            "--supabase-user",
            str(PREVIEW_ADMIN_ID),
            "--label",
            "Local preview",
            "--days",
            "1",
            "--base-url",
            "http://127.0.0.1:8000",
            stdout=out,
        )
        link = next(line for line in out.getvalue().splitlines() if "/panel/invitado/" in line)
        self.path = urlsplit(link.strip()).path
        self.client = Client(enforce_csrf_checks=True)

    def test_the_get_of_the_link_shows_the_button_and_opens_no_session(self):
        response = self.client.get(self.path)

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(PANEL_SESSION_KEY, self.client.session)

    def test_the_post_with_csrf_opens_the_panel_of_the_synthetic_admin(self):
        self.client.get(self.path)
        token = self.client.cookies[settings.CSRF_COOKIE_NAME].value

        response = self.client.post(self.path, {"csrfmiddlewaretoken": token})

        self.assertRedirects(response, "/panel/", fetch_redirect_response=False)
        self.assertEqual(self.client.session[PANEL_SESSION_KEY], str(PREVIEW_ADMIN_ID))
        self.assertEqual(self.client.get("/panel/").status_code, 200)

    def test_the_post_without_csrf_is_refused(self):
        self.assertEqual(self.client.post(self.path).status_code, 403)
        self.assertNotIn(PANEL_SESSION_KEY, self.client.session)
