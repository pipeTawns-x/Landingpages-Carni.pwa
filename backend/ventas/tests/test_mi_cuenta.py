"""The way into «Mi cuenta»: with an account open, the header's account link says so.

The link keeps its address, so it works without JavaScript; src/ui/site-shell.ts opens the window
over the page when it finds `data-mi-cuenta`. Nothing about the person goes into the HTML.
"""

import re
import uuid

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse

from ventas.tests.support import make_store

PAGES = ("ventas:landing", "ventas:catalogo", "ventas:carrito", "ventas:acceso")


def account_links(html):
    """The opening tags of the links to the account page."""
    address = reverse("ventas:acceso")
    return re.findall(rf'<a [^>]*href="{address}"[^>]*>', html)


class AccountDoorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.store = make_store()
        cls.ana = User.objects.create_user(str(uuid.uuid4()), "ana.lopez@example.com")
        cls.dev = User.objects.create_user("dev", "dev@example.com")

    def page(self, name):
        return self.client.get(reverse(name)).content.decode()

    def test_a_visitor_keeps_the_plain_link_to_sign_in(self):
        for name in PAGES:
            with self.subTest(page=name):
                html = self.page(name)
                self.assertNotIn("data-mi-cuenta", html)
                self.assertTrue(account_links(html))

    def test_with_an_account_open_the_header_and_the_menu_open_the_window(self):
        self.client.force_login(self.ana)
        for name in PAGES:
            with self.subTest(page=name):
                marked = [a for a in account_links(self.page(name)) if "data-mi-cuenta" in a]
                # The button of the bar, the card of the menu and its entry, the ones on a phone.
                self.assertEqual(len(marked), 3)
                for link in marked:
                    self.assertIn('aria-haspopup="dialog"', link)
                    self.assertIn("data-whatsapp=", link)
                self.assertIn('aria-label="Mi cuenta"', marked[0])

    def test_the_menu_entry_says_what_it_opens(self):
        # On a phone the bar has no account button: this entry is the only way in.
        self.assertIn(">Club Misericordia</a>", self.page("ventas:catalogo"))
        self.client.force_login(self.ana)

        html = self.page("ventas:catalogo")

        self.assertIn(">Mi cuenta</a>", html)
        self.assertNotIn(">Club Misericordia</a>", html)

    def test_an_address_can_be_saved_from_every_page(self):
        # The window writes with the token of the page it was opened on, the cart included.
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.ana)
        home = {"calle": "Muñoz 120", "ciudad": "San Luis Potosí", "estado": "S.L.P."}
        for name in PAGES:
            with self.subTest(page=name):
                html = browser.get(reverse(name)).content.decode()
                token = re.search(r'value="(\w{64})" data-csrf', html)
                self.assertIsNotNone(token)

                saved = browser.post(
                    "/api/v1/cuenta/direcciones/",
                    home | {"codigo_postal": "78250"},
                    content_type="application/json",
                    headers={"X-CSRFToken": token[1]},
                )

                self.assertEqual(saved.status_code, 201, saved.content)

    def test_nothing_about_the_person_is_written_in_the_page(self):
        self.client.force_login(self.ana)
        for name in PAGES:
            with self.subTest(page=name):
                html = self.page(name)
                self.assertNotIn(self.ana.email, html)
                self.assertNotIn(self.ana.username, html)

    def test_a_user_of_the_blue_admin_has_no_account_window(self):
        self.client.force_login(self.dev)
        self.assertNotIn("data-mi-cuenta", self.page("ventas:carrito"))
