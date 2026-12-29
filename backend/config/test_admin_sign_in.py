"""The sign-in of the Django admin rests after a few wrong passwords (config.admin_sign_in)."""

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from config.admin_sign_in import ATTEMPTS

NAME = "ana.admin"
RIGHT = "Una-clave-de-prueba-2026"


class AdminSignInTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        get_user_model().objects.create_superuser(NAME, "ana@example.test", RIGHT)

    def sign_in(self, password, address="203.0.113.5"):
        form = {"username": NAME, "password": password}
        return self.client.post(reverse("admin:login"), form, REMOTE_ADDR=address)

    def test_the_right_password_opens_the_admin(self):
        response = self.sign_in(RIGHT)

        self.assertRedirects(response, "/accounts/profile/", fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)

    def test_after_too_many_attempts_not_even_the_right_password_goes_in(self):
        for _ in range(ATTEMPTS):
            self.assertEqual(self.sign_in("otra").status_code, 200)

        response = self.sign_in(RIGHT)

        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response.headers)
        self.assertContains(response, "Demasiados intentos", status_code=429)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_the_rest_is_for_the_address_that_insists(self):
        for _ in range(ATTEMPTS + 1):
            self.sign_in("otra")

        self.assertEqual(self.sign_in(RIGHT, address="198.51.100.9").status_code, 302)

    def test_opening_the_page_is_not_an_attempt(self):
        for _ in range(ATTEMPTS + 1):
            self.assertEqual(self.client.get(reverse("admin:login")).status_code, 200)

        self.assertEqual(self.sign_in(RIGHT).status_code, 302)
