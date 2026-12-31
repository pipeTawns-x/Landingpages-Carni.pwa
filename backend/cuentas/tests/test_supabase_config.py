"""What supabase/config.toml says about signing in: the mails in Spanish and no fixed codes."""

import re
import tomllib
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

ROOT = Path(settings.BASE_DIR).parent
CONFIG = ROOT / "supabase" / "config.toml"
COMPOSE = ROOT / ".devcontainer" / "docker-compose.yml"


def config():
    return tomllib.loads(CONFIG.read_text(encoding="utf-8"))


def fixed_codes(toml_text):
    """The phone numbers that would sign in with a code written in the file."""
    return tomllib.loads(toml_text).get("auth", {}).get("sms", {}).get("test_otp", {})


class FixedCodeTests(SimpleTestCase):
    def test_no_phone_signs_in_with_a_code_written_in_the_file(self):
        self.assertEqual(fixed_codes(CONFIG.read_text(encoding="utf-8")), {})

    def test_a_code_turned_on_would_be_seen(self):
        turned_on = '[auth.sms.test_otp]\n4440000000 = "123456"\n'

        self.assertEqual(fixed_codes(turned_on), {"4440000000": "123456"})


class PhoneTests(SimpleTestCase):
    def test_a_phone_counts_as_proved_only_after_its_code(self):
        # Off, Supabase marks any written phone as proved, and a worker is added by that phone.
        self.assertIs(config()["auth"]["sms"]["enable_confirmations"], True)

    def test_an_account_waits_a_minute_between_text_messages(self):
        # The page counts the same minute (ESPERA_REENVIO in static/tienda/acceso.js).
        self.assertEqual(config()["auth"]["sms"]["max_frequency"], "60s")
        self.assertIn("GOTRUE_SMS_MAX_FREQUENCY: 60s", COMPOSE.read_text(encoding="utf-8"))

    def test_few_tries_per_code(self):
        # The page stops at five, and starts over when it is reloaded: this is the limit that holds.
        self.assertLessEqual(config()["auth"]["rate_limit"]["token_verifications"], 10)
        self.assertIn('GOTRUE_RATE_LIMIT_VERIFY: "10"', COMPOSE.read_text(encoding="utf-8"))


class ImageTests(SimpleTestCase):
    def test_every_image_is_pinned_by_its_digest(self):
        # A name such as «v1.22.3» can be published again with something else inside.
        images = re.findall(r"^\s+image:\s*(\S+)", COMPOSE.read_text(encoding="utf-8"), re.M)
        self.assertGreater(len(images), 3)
        for image in images:
            with self.subTest(image=image):
                self.assertRegex(image, r"@sha256:[0-9a-f]{64}$")


class PasswordTests(SimpleTestCase):
    def test_the_server_refuses_what_the_page_refuses(self):
        # static/tienda/acceso.js and the fields of ventas/acceso.html ask for eight.
        self.assertEqual(config()["auth"]["minimum_password_length"], 8)


class MailTests(SimpleTestCase):
    def template(self, name):
        entry = config()["auth"]["email"]["template"][name]
        return entry["subject"], (ROOT / entry["content_path"]).read_text(encoding="utf-8")

    def test_the_password_mail_is_in_spanish_and_comes_back_to_the_sign_in_page(self):
        subject, body = self.template("recovery")

        self.assertIn("contraseña", subject)
        self.assertIn('<html lang="es">', body)
        self.assertIn('href="{{ .RedirectTo }}#type=recovery&token_hash={{ .TokenHash }}"', body)

    def test_the_confirmation_mail_is_in_spanish(self):
        subject, body = self.template("confirmation")

        self.assertIn("código para crear tu cuenta", subject)
        self.assertIn('<html lang="es">', body)
        # A code to type on the page, not a link to press.
        self.assertIn("{{ .Token }}", body)
        self.assertNotIn("{{ .ConfirmationURL }}", body)

    def test_the_sign_in_mail_carries_a_code_in_spanish(self):
        subject, body = self.template("magic_link")

        self.assertIn("código para entrar", subject)
        self.assertIn('<html lang="es">', body)
        self.assertIn("{{ .Token }}", body)
        self.assertNotIn("{{ .ConfirmationURL }}", body)

    def test_the_mails_bring_nothing_from_outside(self):
        for name in ("recovery", "confirmation", "magic_link"):
            body = self.template(name)[1]
            for outside in ("<img", "<link", "<script", "http://", "https://", "url("):
                self.assertNotIn(outside, body, name)

    def test_the_link_may_come_back_to_the_local_store(self):
        allowed = config()["auth"]["additional_redirect_urls"]

        self.assertIn("http://localhost:8000/acceso/", allowed)
        self.assertIn("http://127.0.0.1:8000/acceso/", allowed)
