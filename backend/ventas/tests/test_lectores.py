"""Who may read the pages of the store in bulk."""

import re
from unittest import mock

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from config.lectores import AI_READERS
from ventas import lectores
from ventas.tests.support import make_store

BROWSER = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Safari/604.1"
GOOGLE = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"


class ReadersOfAiModelsTests(TestCase):
    def setUp(self):
        self.url = reverse("ventas:catalogo")

    def status(self, agent):
        return self.client.get(self.url, headers={"user-agent": agent}).status_code

    def test_they_are_refused_by_name_and_people_and_search_engines_are_not(self):
        for reader in AI_READERS:
            with self.subTest(reader):
                agent = f"Mozilla/5.0 (compatible; {reader}/1.0)"
                self.assertEqual(self.status(agent), 403)
                self.assertEqual(self.status(agent.lower()), 403)

        self.assertEqual(self.status(BROWSER), 200)
        self.assertEqual(self.status(GOOGLE), 200)

    def test_robots_asks_the_same_ones_to_stay_out(self):
        rules = (settings.WHITENOISE_ROOT / "robots.txt").read_text(encoding="utf-8")
        for_ai, for_all = rules.split("User-agent: *\n")

        self.assertEqual(tuple(re.findall(r"User-agent: (.+)", for_ai)), AI_READERS)
        self.assertTrue(for_ai.rstrip().endswith("Disallow: /"))
        closed = re.findall(r"Disallow: (.+)", for_all)
        self.assertIn(reverse("panel:inicio"), closed)
        self.assertIn(reverse("ventas:carrito"), closed)
        self.assertFalse([path for path in closed if self.url.startswith(path)])


class PagesPerMinuteTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.enterContext(override_settings(STORE_PAGES_PER_MINUTE=3))
        sheet = reverse("ventas:producto", args=[make_store()["bistec"].pk])
        self.pages = [reverse("ventas:catalogo"), sheet, sheet]
        for page in self.pages:
            self.assertEqual(self.client.get(page).status_code, 200)

    def test_who_opens_pages_like_a_program_waits_a_minute(self):
        for page in self.pages:
            response = self.client.get(page)
            self.assertEqual(response.status_code, 429)
            self.assertEqual(response["Retry-After"], "60")
        self.assertIn("Espera un minuto", response.content.decode())

    def test_our_own_reader_goes_on_with_its_pass(self):
        mine = {lectores.HEADER: lectores.pase()}
        self.assertEqual(self.client.get(self.pages[0], headers=mine).status_code, 200)

        forged = {lectores.HEADER: signing.TimestampSigner(salt="other").sign("lector")}
        self.assertEqual(self.client.get(self.pages[0], headers=forged).status_code, 429)
        with mock.patch.object(lectores, "SECONDS", -1):
            self.assertEqual(self.client.get(self.pages[0], headers=mine).status_code, 429)
