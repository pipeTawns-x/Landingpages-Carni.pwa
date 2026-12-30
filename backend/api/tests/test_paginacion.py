"""The catalogue in trays: `/api/v1/productos/` and `/productos/` hand it out by cursor."""

import html
import json
import re
from base64 import b64encode
from decimal import Decimal
from urllib.parse import urlencode

from django.core.cache import cache

from api.tests.test_productos import LIST_URL, ApiTestCase
from inventory.models import Product
from panel.tests import sign_in_as_panel_admin
from ventas import catalog

STORE_URL = "/productos/"
CARD = re.compile(r'data-product-id="(\d+)"')
MORE = re.compile(r"<a [^>]*data-more-products[^>]*>")
TOO_MANY = "Hiciste muchas consultas seguidas. Espera un minuto e intenta otra vez."
GONE = "Ese punto del catálogo ya no sirve. Vuelve a abrir el catálogo."


def attribute(tag, name):
    found = re.search(rf'\s{name}="([^"]*)"', tag)
    return html.unescape(found[1]) if found else None


def cursor(position):
    return b64encode(urlencode({"p": position}).encode()).decode()


class TrayCase(ApiTestCase):
    def setUp(self):
        cache.clear()
        # The test of the limit spends it: whatever runs next in this process starts from zero.
        self.addCleanup(cache.clear)

    def fill(self, count, name="Corte {:02d}", **fields):
        return [
            Product.objects.create(
                category=self.store["meat"],
                name=name.format(number),
                price_per_kg=Decimal("10.00"),
                **fields,
            )
            for number in range(count)
        ]

    def expected(self, **params):
        products, _, _ = catalog.from_address(catalog.active_products(), params)
        return [product.pk for product in products]

    def tray(self, url=LIST_URL, **params):
        response = self.client.get(url, params) if params else self.client.get(url)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def walk(self, tray):
        """The ids of this tray and of every one after it."""
        ids = [one["id"] for one in tray["productos"]]
        while tray["siguiente"]:
            tray = self.tray(tray["siguiente"])
            ids += [one["id"] for one in tray["productos"]]
        return ids

    def painted(self, url, **extra):
        """A page or a fragment: (html, the ids of its cards, the link to the next tray)."""
        response = self.client.get(url, **extra)
        self.assertEqual(response.status_code, 200, url)
        page = response.content.decode()
        more = MORE.search(page)
        return page, [int(pk) for pk in CARD.findall(page)], more[0] if more else None


class ApiTrayTests(TrayCase):
    def test_twelve_to_a_tray_with_the_total_and_the_way_on(self):
        self.fill(30)

        data = self.tray()

        self.assertEqual(set(data), {"total", "siguiente", "anterior", "productos"})
        self.assertEqual(data["total"], len(self.expected()))
        self.assertEqual(len(data["productos"]), 12)
        self.assertIsNone(data["anterior"])
        self.assertIn("despues=", data["siguiente"])
        self.assertNotIn("page=", data["siguiente"])
        self.assertEqual(self.walk(data), self.expected())

    def test_the_caller_may_ask_for_a_size_up_to_48(self):
        self.fill(60)

        small = self.tray(cuantos=5)

        self.assertEqual(len(small["productos"]), 5)
        self.assertIn("cuantos=5", small["siguiente"])
        self.assertEqual(len(self.tray(cuantos=1000)["productos"]), 48)
        self.assertEqual(len(self.tray(cuantos="muchos")["productos"]), 12)

    def test_going_back_gives_the_tray_before(self):
        self.fill(30)
        first = self.tray()

        back = self.tray(self.tray(first["siguiente"])["anterior"])

        self.assertEqual(back["productos"], first["productos"])
        self.assertIsNone(back["anterior"])

    def test_names_that_repeat_are_neither_doubled_nor_skipped(self):
        self.fill(30, name="Corte")

        self.assertEqual(self.walk(self.tray()), self.expected())

    def test_a_change_halfway_repeats_nothing_and_skips_nothing(self):
        cuts = self.fill(30)
        first = self.tray()
        shown = [one["id"] for one in first["productos"]]
        Product.objects.get(pk=shown[-1]).delete()  # the cursor stands on it
        cuts[2].is_active = False
        cuts[2].save(update_fields=["is_active"])
        before = self.fill(1, name="Aaa nuevo")[0]
        self.fill(1, name="Zzz nuevo")
        Product.objects.filter(pk=cuts[-1].pk).update(price_per_kg=Decimal("99.00"))

        rest = self.walk(self.tray(first["siguiente"]))

        self.assertEqual(rest, [pk for pk in self.expected() if pk not in {*shown, before.pk}])
        self.assertEqual(len(rest), len(set(rest)))
        self.assertFalse(set(rest) & set(shown))

    def test_a_search_and_a_category_travel_with_the_cursor(self):
        self.fill(8, name="Rib {:02d}")
        self.fill(8, name="Paquete {:02d}", description="Trae rib eye.")
        self.fill(8)
        params = {"q": "rib", "category": str(self.store["meat"].pk)}

        data = self.tray(cuantos=5, **params)

        self.assertIn("q=rib", data["siguiente"])
        self.assertIn(f"category={self.store['meat'].pk}", data["siguiente"])
        self.assertEqual(data["total"], 16)
        self.assertEqual(self.walk(data), self.expected(**params))

    def test_a_cursor_that_was_tampered_with_is_a_404(self):
        for position in (
            None,
            "[",
            "[" * 6000,
            json.dumps({"name": "a"}),
            json.dumps([1]),
            json.dumps(["a", "b"]),
            json.dumps(["a", True]),
            json.dumps(["a", 2**70]),
            json.dumps(["a\x00", 1]),
            json.dumps(["\ud800", 1]),
        ):
            token = "basura" if position is None else cursor(position)
            with self.subTest(position=(position or "basura")[:20]):
                response = self.client.get(LIST_URL, {"despues": token})
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.json()["detail"], GONE)

    def test_the_administrator_reads_in_trays_too(self):
        retired = self.fill(30, is_active=False)
        sign_in_as_panel_admin(self.client)

        ids = self.walk(self.tray())

        self.assertLessEqual({one.pk for one in retired}, set(ids))
        self.assertEqual(len(ids), Product.objects.count())


class PaintedTrayTests(TrayCase):
    def test_the_same_address_hands_the_cards_already_painted(self):
        self.fill(30)
        total = len(self.expected())

        response = self.client.get(LIST_URL, HTTP_ACCEPT="text/html")
        page, ids, more = self.painted(LIST_URL, HTTP_ACCEPT="text/html")

        self.assertTrue(response["Content-Type"].startswith("text/html"))
        self.assertIn("Accept", response["Vary"])
        self.assertNotIn("<html", page)
        self.assertIn(f'data-total="{total}"', page)
        self.assertIn("Configurar y agregar", page)
        self.assertEqual(ids, self.expected()[:12])
        self.assertTrue(attribute(more, "href").startswith(f"{STORE_URL}?despues="))
        while more:
            url = attribute(more, "data-more-from")
            self.assertTrue(url.startswith(f"{LIST_URL}?despues="))
            _, batch, more = self.painted(url, HTTP_ACCEPT="text/html")
            ids += batch
        self.assertEqual(ids, self.expected())

    def test_a_caller_that_accepts_anything_gets_json(self):
        response = self.client.get(LIST_URL, HTTP_ACCEPT="*/*")

        self.assertEqual(response["Content-Type"], "application/json")


class ReadLimitTests(TrayCase):
    def read(self, times, **extra):
        for _ in range(times):
            self.assertEqual(self.client.get(LIST_URL, {"cuantos": 1}, **extra).status_code, 200)

    def test_the_121st_read_of_a_minute_is_told_to_wait(self):
        self.read(120)

        response = self.client.get(LIST_URL)
        painted = self.client.get(LIST_URL, HTTP_ACCEPT="text/html")

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response["Retry-After"], "60")
        self.assertEqual(response.json()["detail"], TOO_MANY)
        self.assertEqual(painted.status_code, 429)
        self.assertIn(TOO_MANY, painted.content.decode())
        self.read(1, REMOTE_ADDR="203.0.113.9")

    def test_the_administrator_is_not_held_back(self):
        sign_in_as_panel_admin(self.client)

        self.read(121)


class StorePageTrayTests(TrayCase):
    def test_the_store_hands_the_same_trays_and_never_a_page_number(self):
        self.fill(30)
        total = len(self.expected())

        page, ids, more = self.painted(STORE_URL)

        self.assertEqual(ids, self.expected()[:12])
        self.assertIn(f"12 de {total} productos.", page)
        self.assertNotIn("Página", page)
        self.assertNotIn("Ver desde el principio", page)
        self.assertIn('aria-live="polite"', page)
        self.assertEqual(attribute(more, "data-more-from").split("?")[0], LIST_URL)
        seen = len(ids)
        while more:
            url = attribute(more, "href")
            self.assertTrue(url.startswith(f"{STORE_URL}?despues="))
            page, batch, more = self.painted(url)
            seen += len(batch)
            ids += batch
            self.assertIn(f"{seen} de {total} productos.", page)
            self.assertIn("Ver desde el principio", page)
        self.assertEqual(ids, self.expected())

    def test_an_old_page_address_still_opens(self):
        self.fill(30)
        expected = self.expected()
        last = (len(expected) - 1) // 12 * 12

        for number, start in (("2", 12), ("999", last), ("abc", 0), ("-3", 0), ("1" * 30, last)):
            with self.subTest(page=number[:5]):
                _, ids, _ = self.painted(f"{STORE_URL}?page={number}")
                self.assertEqual(ids, expected[start : start + 12])
        _, _, more = self.painted(f"{STORE_URL}?page=2")
        self.assertNotIn("page=", attribute(more, "href"))

    def test_a_broken_link_goes_back_to_the_start_of_the_same_search(self):
        for position in ("basura", cursor(json.dumps(["zzz", 10**9]))):
            with self.subTest(position=position[:8]):
                response = self.client.get(STORE_URL, {"q": "a", "despues": position})
                self.assertRedirects(response, f"{STORE_URL}?q=a", fetch_redirect_response=False)
