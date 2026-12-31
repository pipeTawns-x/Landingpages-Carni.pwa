"""`/api/v1/cuenta/foto/`: a photo goes in by what its bytes are, and comes out to its owner."""

from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from api.tests.test_cuenta import (
    ACCOUNT_URL,
    ANA,
    CARLA,
    browser,
    make_account,
    open_session,
    with_key,
)
from cuentas.foto import MOST_BYTES, NOT_A_PHOTO, TOO_BIG
from cuentas.models import FotoDeCuenta

URL = "/api/v1/cuenta/foto/"
JPEG = b"\xff\xd8\xff\xe0" + b"j" * 60
PNG = b"\x89PNG\r\n\x1a\n" + b"p" * 60
WEBP = b"RIFF\x40\x00\x00\x00WEBPVP8 " + b"w" * 60


class FotoTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        make_account(ANA, "Ana Ruiz")
        make_account(CARLA, "Carla Villar")

    def put(self, client, data, kind="image/jpeg", **extra):
        return client.generic("PUT", URL, data, content_type=kind, **extra)

    def test_each_kind_goes_in_and_comes_out_as_what_it_is(self):
        client = with_key(ANA)
        for data, kind in ((JPEG, "image/jpeg"), (PNG, "image/png"), (WEBP, "image/webp")):
            with self.subTest(kind=kind):
                # What the request declares does not count.
                saved = self.put(client, data, "image/gif")
                self.assertEqual(saved.status_code, 200)
                shown = client.get(saved.json()["foto"])
                self.assertEqual(shown.content, data)
                self.assertEqual(shown["Content-Type"], kind)
                self.assertEqual(shown["X-Content-Type-Options"], "nosniff")
                self.assertEqual(shown["Cache-Control"], "private, no-store")
                self.assertIn("sandbox", shown["Content-Security-Policy"])
        self.assertEqual(FotoDeCuenta.objects.count(), 1)

    def test_it_changes_ten_times_in_a_minute_and_no_more(self):
        client = with_key(ANA)
        for _ in range(10):
            self.assertEqual(self.put(client, b"nothing").status_code, 400)

        self.assertEqual(self.put(client, b"nothing").status_code, 429)

    def test_what_is_not_a_photo_is_refused_whatever_it_says_it_is(self):
        client = with_key(ANA)
        for data in (b"<svg onload=alert(1)>", b"<!doctype html>", b"GIF89a", b"RIFFxxxxWAVE", b""):
            with self.subTest(data=data):
                refused = self.put(client, data)
                self.assertEqual(refused.status_code, 400)
                self.assertEqual(refused.json(), {"detail": NOT_A_PHOTO})
        self.assertEqual(self.put(client, b"{}", "application/json").status_code, 400)
        self.assertFalse(FotoDeCuenta.objects.exists())

    def test_the_size_has_a_limit(self):
        client = with_key(ANA)
        exact = JPEG + b"x" * (MOST_BYTES - len(JPEG))
        self.assertEqual(self.put(client, exact).status_code, 200)
        refused = self.put(client, exact + b"x")
        self.assertEqual(refused.status_code, 413)
        self.assertEqual(refused.json(), {"detail": TOO_BIG})
        self.assertEqual(bytes(FotoDeCuenta.objects.get().image), exact)

    def test_nobody_else_sees_it(self):
        self.put(with_key(ANA), JPEG)
        self.assertEqual(with_key(CARLA).get(URL).status_code, 404)
        self.assertEqual(APIClient().get(URL).status_code, 401)
        self.assertEqual(self.put(APIClient(), JPEG).status_code, 401)
        self.assertIsNone(with_key(CARLA).get(ACCOUNT_URL).json()["foto"])

    def test_taking_it_away_is_only_of_ones_own(self):
        self.put(with_key(ANA), JPEG)
        self.assertEqual(with_key(CARLA).delete(URL).status_code, 204)
        self.assertEqual(with_key(ANA).get(URL).status_code, 200)
        self.assertEqual(with_key(ANA).delete(URL).status_code, 204)
        self.assertEqual(with_key(ANA).get(URL).status_code, 404)
        self.assertIsNone(with_key(ANA).get(ACCOUNT_URL).json()["foto"])

    def test_the_browser_needs_the_token_of_the_page(self):
        client = browser()
        open_session(client, ANA)
        self.assertEqual(self.put(client, JPEG).status_code, 403)
        token = client.cookies["csrftoken"].value
        self.assertEqual(self.put(client, JPEG, HTTP_X_CSRFTOKEN=token).status_code, 200)

    def test_a_new_photo_has_a_new_address(self):
        client = with_key(ANA)
        first = self.put(client, JPEG).json()["foto"]
        self.assertEqual(client.get(ACCOUNT_URL).json()["foto"], first)
        self.assertNotEqual(self.put(client, PNG).json()["foto"], first)
