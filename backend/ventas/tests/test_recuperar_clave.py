"""«¿Olvidaste tu contraseña?» on the sign-in page: what static/tienda/acceso.js reads."""

import re
from pathlib import Path

from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import reverse

from ventas.tests.support import make_store

STYLES = Path(settings.BASE_DIR).parent / "css" / "pages" / "acceso-page.css"


@override_settings(
    SUPABASE_URL="http://supabase.test", SUPABASE_PUBLISHABLE_KEY="sb_publishable_test"
)
class ForgottenPasswordPageTests(TestCase):
    def setUp(self):
        make_store()
        self.html = self.client.get(reverse("ventas:acceso")).content.decode()

    def form(self, form_id):
        return re.search(rf'<form id="{form_id}".*?</form>', self.html, flags=re.DOTALL).group(0)

    def fields(self, form_id):
        return set(re.findall(r'<input[^>]*\bname="([^"]+)"', self.form(form_id)))

    def test_the_sign_in_form_offers_to_recover_the_password(self):
        self.assertRegex(
            self.form("form-ingresar"),
            r'data-accion="ver-recuperar"[^>]*>¿Olvidaste tu contraseña\?<',
        )

    def test_it_asks_only_for_the_email(self):
        self.assertEqual(self.fields("form-recuperar"), {"email"})
        self.assertIn('data-accion="ver-ingresar"', self.form("form-recuperar"))

    def test_the_new_password_is_typed_twice_with_the_strength_meter(self):
        form = self.form("form-nueva")

        self.assertEqual(self.fields("form-nueva"), {"password", "password_confirm"})
        self.assertIn('data-medidor="nueva-clave"', form)
        self.assertEqual(form.count('autocomplete="new-password"'), 2)

    def test_neither_form_sends_anything_by_itself(self):
        for form_id in ("form-recuperar", "form-nueva"):
            tag = self.form(form_id).split(">", 1)[0]
            self.assertIn('method="post"', tag)
            self.assertIn("novalidate", tag)
            self.assertIn("data-error", self.form(form_id))

    def test_each_mode_shows_its_own_form(self):
        css = STYLES.read_text(encoding="utf-8")

        for mode, form_id in (("recuperar", "form-recuperar"), ("nueva", "form-nueva")):
            self.assertIn(f'#acceso[data-modo="{mode}"] > #{form_id}', css)
