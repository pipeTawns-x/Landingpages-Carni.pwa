"""The orders board as a React island over the server-rendered board (progressive enhancement).

The page carries its data in a `json_script`, loads the island's Vite entry, and keeps the plain
forms of `orders:mover`, so without JavaScript the board still moves orders.
"""

import json
import re
import tempfile
from pathlib import Path

from django.test import override_settings
from django.urls import reverse

from ventas import domain
from ventas.tests.support import SalesTestCase
from ventas.tests.test_dashboard import make_order

ENTRY = "src/entry/panel-pedidos.tsx"
MANIFEST = {
    ENTRY: {"file": "assets/panel-pedidos-a1b2.js", "src": ENTRY, "isEntry": True},
    "src/entry/shell.ts": {"file": "assets/shell-c3d4.js", "src": "src/entry/shell.ts"},
    "src/entry/panel-fondo.ts": {
        "file": "assets/panel-fondo-e5f6.js",
        "src": "src/entry/panel-fondo.ts",
    },
}


class WithViteManifest:
    """A manifest that names the island's entry, so the tests do not wait for `build:django`."""

    def setUp(self):
        super().setUp()
        from ventas.templatetags import vite

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "manifest.json"
        path.write_text(json.dumps(MANIFEST), encoding="utf-8")
        override = override_settings(VITE_MANIFEST_PATH=path, STATIC_URL="/static/")
        override.enable()
        self.addCleanup(override.disable)
        vite.clear_cache()
        self.addCleanup(vite.clear_cache)


def board_data(html):
    match = re.search(r'<script id="tablero-datos" type="application/json">(.*?)</script>', html)
    assert match, "the page has no json_script with the board data"
    return json.loads(match.group(1))


class BoardIslandTests(WithViteManifest, SalesTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("orders:board")

    def test_the_page_carries_the_board_data_in_a_json_script(self):
        order = make_order("confirmed", name="Ana", total="385.00", delivery_type="delivery")

        data = board_data(self.client.get(self.url).content.decode())

        self.assertEqual(
            [column["status"] for column in data["columns"]],
            ["confirmed", "preparing", "ready", "out_for_delivery", "delivered"],
        )
        card = data["columns"][0]["orders"][0]
        self.assertEqual(card["id"], str(order.pk))
        self.assertEqual(card["customer"], "Ana")
        self.assertEqual(card["total"], "385.00")
        self.assertEqual(card["deliveryType"], "delivery")
        self.assertEqual(card["moveUrl"], reverse("orders:mover", args=[order.pk]))
        self.assertTrue(data["csrfToken"])
        self.assertEqual(data["boardUrl"], self.url)

    def test_the_flow_is_the_one_of_the_domain_so_the_island_invents_no_rules(self):
        data = board_data(self.client.get(self.url).content.decode())

        for delivery_type in ("pickup", "delivery"):
            for status in domain.STATUS_LABELS:
                expected = [
                    {"to": to, "label": domain.move_label(to, delivery_type)}
                    for to in domain.allowed_moves(status, delivery_type)
                    if to != "cancelled"
                ]
                with self.subTest(delivery_type=delivery_type, status=status):
                    self.assertEqual(data["flow"][delivery_type].get(status, []), expected)

    def test_the_page_mounts_the_island_from_its_vite_entry(self):
        html = self.client.get(self.url).content.decode()

        self.assertIn("data-board-island", html)
        self.assertIn('src="/static/vite/assets/panel-pedidos-a1b2.js"', html)

    def test_the_page_still_has_the_forms_that_work_without_javascript(self):
        order = make_order("confirmed", name="Ana")

        html = self.client.get(self.url).content.decode()

        self.assertIn("data-board-fallback", html)
        self.assertIn(f'action="{reverse("orders:mover", args=[order.pk])}"', html)
        self.assertEqual(html.count('data-kanban-col="'), 5)

    def test_the_ticket_dialogs_stay_in_the_cards_and_the_page_has_a_place_to_move_them_to(self):
        order = make_order("confirmed", name="Ana")

        html = self.client.get(self.url).content.decode()

        # Without JavaScript the dialog is in its card; the island moves it to `data-board-dialogs`.
        self.assertLess(html.index(f'id="pedido-{order.pk}"'), html.index("data-board-island"))
        self.assertIn("data-board-dialogs", html)

    def test_a_name_typed_by_a_customer_is_escaped_in_the_json_script(self):
        make_order("confirmed", name="</script><b>x</b>")

        html = self.client.get(self.url).content.decode()

        self.assertNotIn("</script><b>x</b>", html)
        self.assertEqual(
            board_data(html)["columns"][0]["orders"][0]["customer"], "</script><b>x</b>"
        )
