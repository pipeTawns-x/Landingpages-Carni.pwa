"""Inventario: one view with the products, what comes in, the packages, the discounts and the book.

Eduardo, 2026-12-22: «desde una misma vista podamos controlar todo lo del inventario […] ¿para qué
quiero más vistas?», and the history is «todas las compras, desde la más reciente hasta la primera».
"""

import re
from datetime import timedelta
from decimal import Decimal

from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from inventory.models import Promotion
from panel.inventario import HISTORY_PAGE, SECTIONS, address, history, product_filters
from ventas.catalog import SEARCH_MAX_LENGTH
from ventas.models import StockMovement
from ventas.services import GatewayUnavailable
from ventas.tests.support import SalesTestCase
from ventas.tests.test_packages_in_store import make_package


def text_of(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


class InventoryTestCase(SalesTestCase):
    def html(self, section="productos", **params):
        response = self.client.get(address(section, **params))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def rows(self, html):
        """The names of the products of the table, in order."""
        return re.findall(r'<tr id="p-\d+".*?<a [^>]*>([^<]+)</a>', html, re.S)


class SectionsTests(InventoryTestCase):
    def test_the_five_sections_are_one_page_and_the_open_one_is_marked(self):
        for key in SECTIONS:
            with self.subTest(section=key):
                html = self.html(key)
                bar = html[html.index('aria-label="Secciones del inventario"') :]
                bar = bar[: bar.index("</nav>")]
                self.assertEqual(len(re.findall("<a ", bar)), 5)
                self.assertEqual(
                    re.findall(r'href="([^"]*)" aria-current="page"', bar),
                    [address(key).replace("&", "&amp;")],
                )

    def test_a_section_has_one_name_on_every_screen(self):
        html = self.html("descuentos")
        bar = html[html.index('aria-label="Secciones del inventario"') :]
        bar = bar[: bar.index("</nav>")]

        self.assertIn("Descuentos", bar)
        # «Ofertas» is a category of the store, not this section.
        self.assertNotIn("Ofertas", bar)

    def test_an_address_written_by_hand_never_breaks_the_page(self):
        """PostgreSQL refuses a NUL in a text and an integer longer than its column."""
        cases = {
            "productos": {"category": "9" * 12, "q": "rib\x00eye"},
            "historial": {"q": "rib\x00eye"},
        }
        for section, params in cases.items():
            with self.subTest(section=section):
                found = product_filters if section == "productos" else history
                request = RequestFactory().get("/", params)

                clean = found(request) if section == "productos" else found(request.GET)

                self.assertEqual(clean.get("category", ""), "")
                self.assertEqual(clean.get("q", clean.get("query")), "ribeye")

    def test_a_very_long_search_is_cut_like_the_one_of_the_store(self):
        clean = product_filters(RequestFactory().get("/", {"q": "a" * 500}))

        self.assertEqual(len(clean["q"]), SEARCH_MAX_LENGTH)

    def test_a_section_that_does_not_exist_opens_the_products(self):
        self.assertIn('data-seccion="productos"', self.html(None, seccion="otra"))

    def test_a_visitor_is_sent_to_the_way_in(self):
        self.client.logout()

        self.assertRedirects(
            self.client.get(address("historial")),
            reverse("panel:acceso"),
            fetch_redirect_response=False,
        )


class ProductsTests(InventoryTestCase):
    def test_each_product_is_a_row_to_edit_count_receive_discount_or_remove(self):
        bistec = self.store["bistec"]
        html = self.html()
        row = html[html.index(f'<tr id="p-{bistec.pk}"') :]
        row = row[: row.index("</tr>")]

        self.assertEqual(sorted(self.rows(html)), ["Bistec", "Camiseta", "Molida"])
        self.assertIn('value="200.00"', row)
        for link in (
            reverse("inventory:update", args=[bistec.pk]),
            reverse("inventory:delete", args=[bistec.pk]),
            reverse("panel:inv_recibir"),
            reverse("panel:inv_conteo"),
            address("descuentos", producto=bistec.pk).replace("&", "&amp;"),
        ):
            with self.subTest(link=link):
                self.assertIn(link, row)

    def test_it_filters_by_name_category_and_state(self):
        self.store["bistec"].stock = Decimal("8")
        self.store["bistec"].save(update_fields=["stock"])

        self.assertEqual(self.rows(self.html(q="moli")), ["Molida"])
        self.assertEqual(self.rows(self.html(category=self.store["merch"].pk)), ["Camiseta"])
        self.assertNotIn("Bistec", self.rows(self.html(estado="agotado")))
        # A category or a state that does not exist is no filter.
        self.assertEqual(len(self.rows(self.html(category="²", estado="otro"))), 3)

    def test_a_package_is_not_a_row_of_the_products(self):
        make_package(self.store["merch"], name="Paquete Uno")

        self.assertNotIn("Paquete Uno", self.rows(self.html()))
        self.assertIn("Paquete Uno", self.html("paquetes"))


class EntriesTests(InventoryTestCase):
    TASKS = ("mercancia", "conteo", "pieza", "despiece", "traspaso", "disponibilidad")

    def test_each_task_has_its_form_with_the_token(self):
        for task in self.TASKS:
            with self.subTest(task=task):
                html = self.html("entradas", registrar=task)
                forms = re.findall(
                    r'<form method="post".*?</form>', html[html.index("<main") :], re.S
                )
                self.assertEqual(len(forms), 1)
                self.assertIn("csrfmiddlewaretoken", forms[0])
                self.assertRegex(forms[0], r'<button type="submit"')

    def test_a_form_with_an_error_comes_back_with_what_was_typed(self):
        response = self.client.post(
            reverse("panel:compras"),
            {
                "action": "purchase",
                "product": self.store["bistec"].pk,
                "qty": "-3",
                "total_cost": "9",
            },
        )
        html = response.content.decode()

        self.assertEqual(response.status_code, 200)
        self.assertIn('data-seccion="entradas"', html)
        self.assertIn('value="-3"', html)
        self.assertIn('aria-invalid="true"', html)
        self.assertEqual(self.gateway.purchases, [])


class PackagesTests(InventoryTestCase):
    def test_each_package_says_what_it_brings_with_its_names(self):
        package = make_package(self.store["merch"], name="Paquete Uno")
        text = text_of(self.html("paquetes"))

        for line in package.package.items.select_related("product"):
            name = line.product.name if line.product else line.name
            with self.subTest(line=name):
                self.assertRegex(text, rf"\d (kg de |paquetes? de )?{re.escape(name)}")
        self.assertIn(reverse("inventory:package_update", args=[package.pk]), self.html("paquetes"))


class DiscountsTests(InventoryTestCase):
    def test_the_form_comes_with_the_product_of_the_row_and_the_list_says_the_state(self):
        bistec, now = self.store["bistec"], timezone.now()
        for start, value in ((now + timedelta(days=5), "5"), (now - timedelta(days=1), "10")):
            Promotion.objects.create(
                product=bistec,
                kind="percent",
                value=Decimal(value),
                starts_at=start,
                ends_at=start + timedelta(days=9),
            )
        html = self.html("descuentos", producto=bistec.pk)
        text = text_of(html[html.index("<main") :])

        self.assertRegex(html, rf'<option value="{bistec.pk}" selected>')
        # The one running now goes first.
        self.assertLess(text.index("10 %"), text.index("5 %"))


class HistoryTests(InventoryTestCase):
    def move(self, product, delta, reason, days=0, **fields):
        return StockMovement.objects.create(
            product=self.store[product],
            delta=Decimal(delta),
            reason=reason,
            created_at=timezone.now() - timedelta(days=days),
            **fields,
        )

    def names(self, html):
        table = html[html.index('id="historial-titulo"') :]
        return re.findall("Bistec|Molida|Camiseta", table[: table.index("</section>")])

    def test_it_goes_from_the_newest_to_the_first_one_ever(self):
        self.move("camiseta", "1", "purchase", days=400)
        for day in range(HISTORY_PAGE):
            self.move("bistec", "1", "purchase", days=day + 1)
        self.move("molida", "-1", "sale")

        self.assertEqual(self.names(self.html("historial"))[0], "Molida")
        self.assertEqual(self.names(self.html("historial", pagina=2))[-1], "Camiseta")

    def test_it_filters_by_what_happened_and_by_product(self):
        self.move("bistec", "10", "purchase")
        self.move("molida", "-1", "sale")
        self.move("camiseta", "2", "count")

        for params, expected in (
            ({"tipo": "entradas"}, "Bistec"),
            ({"tipo": "ventas"}, "Molida"),
            ({"tipo": "conteos"}, "Camiseta"),
            ({"q": "camis"}, "Camiseta"),
        ):
            with self.subTest(**params):
                self.assertEqual(set(self.names(self.html("historial", **params))), {expected})

    def test_a_purchase_says_what_it_cost_and_without_the_costs_the_book_still_opens(self):
        self.move("bistec", "10", "purchase", lot_id=7)
        self.gateway.lots = [
            {"lot_id": 7, "total_cost": Decimal("1560.00"), "expected_margin_pct": Decimal("40.00")}
        ]
        html = self.html("historial")

        self.assertIn("$1,560.00", html)
        # The margin it leaves has a column of its own, and its name.
        self.assertRegex(html, r'<th[^>]*scope="col"[^>]*>Margen</th>')
        self.assertRegex(html, r"<td[^>]*>40 %</td>")
        self.assertNotIn("deja 40", html)

        self.gateway.errors["recent_purchases"] = GatewayUnavailable()
        html = self.html("historial")
        self.assertNotIn("$1,560.00", html)
        self.assertEqual(self.names(html), ["Bistec"])

    def test_a_note_is_drawn_as_text(self):
        self.move("bistec", "1", "adjustment", note="<b onmouseover=x>")

        self.assertNotIn("<b onmouseover", self.html("historial"))
