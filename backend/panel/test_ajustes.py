"""Tests of Ajustes (/panel/ajustes/): one page with its sections; each saves its own part.

«que no sea tal como la estás haciendo» (Eduardo, 2026-12-22): every control here changes something
the store already obeys. The exchange rate keeps its own tests in `panel.test_secciones`.
"""

import datetime
import json
import re
from decimal import Decimal
from unittest import mock

from django.contrib.messages import get_messages
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from panel.ajustes import SECTIONS
from panel.test_secciones import FxGateway
from panel.tests import sign_in_as_panel_admin
from ventas.models import DeliveryZone, ShopSettings, StoreProfile, StoreSettings
from ventas.services import GatewayError

STORE = {
    "phone": "444 271 54 70",
    "whatsapp": "+52 444 318 1507",
    "email": "hola@example.com",
    "street": "Agua Marina 110, Manuel J. Othón",
    "city": "78150 San Luis Potosí, S.L.P.",
    "open_days": ["1", "2", "3", "4", "5"],
    "opens": "09:00",
    "closes": "18:30",
    "closed_on_holidays": "on",
}
RULES = {
    "min_pickup": "0",
    "min_delivery": "200",
    "order_max_mxn": "15000",
    "max_line_weight_kg": "25",
    "delivery_window_hours": "3",
    "checkout_minutes": "60",
}


class AjustesTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.admin_id = sign_in_as_panel_admin(self.client)
        self.gateway = FxGateway()
        self.enterContext(mock.patch("ventas.services.get_gateway", return_value=self.gateway))
        self.url = reverse("panel:ajustes")

    def section(self, key):
        return f"{self.url}?seccion={key}"

    def save(self, key, data):
        return self.client.post(self.section(key), data)

    def said(self, response):
        return [str(message) for message in get_messages(response.wsgi_request)]


class SectionsTests(AjustesTestCase):
    KEYS = ["tienda", "pedidos", "envio", "dolares", "apariencia", "equipo", "cuenta", "seguridad"]

    def test_the_index_links_every_section_with_what_each_one_has_now(self):
        html = self.client.get(self.url).content.decode()

        links = re.findall(r'data-aj-ir="(\w+)" href="([^"]+)"', html)
        self.assertEqual([key for key, _ in links], self.KEYS)
        self.assertEqual(links[1][1], self.section("pedidos"))
        # The dollar at the rate it is charged with, not the one that was typed.
        for value in (
            "+52 444 271 5470",
            "$150 a domicilio",
            '<small data-aj-valor="dolares">$18.13',
            "Vidrio",
        ):
            with self.subTest(value=value):
                self.assertIn(value, html)

    def test_each_section_says_its_name_and_carries_its_icon(self):
        names = {key: section.label for key, section in SECTIONS.items()}
        self.assertEqual(
            names,
            {
                "tienda": "Tienda",
                "pedidos": "Pedidos",
                "envio": "Envío",
                "dolares": "Dólares",
                "apariencia": "Apariencia",
                "equipo": "Equipo",
                "cuenta": "Cuenta",
                "seguridad": "Seguridad",
            },
        )
        html = self.client.get(self.url).content.decode()
        for key, label in names.items():
            with self.subTest(section=key):
                entry = re.search(rf'<a data-aj-ir="{key}".*?</a>', html, re.S).group(0)
                self.assertIn(f"<strong>{label}</strong>", entry)
                self.assertIn('<svg class="vivo', entry)

    def test_with_no_section_asked_for_the_first_one_waits_beside_the_index(self):
        html = self.client.get(self.url).content.decode()

        shown = re.findall(r'<section id="aj-(\w+)"([^>]*)>', html)
        self.assertEqual([key for key, rest in shown if "hidden" not in rest], ["tienda"])

    def test_only_the_section_asked_for_is_open(self):
        html = self.client.get(self.section("envio")).content.decode()

        shown = re.findall(r'<section id="aj-(\w+)"([^>]*)>', html)
        self.assertEqual([key for key, _ in shown], self.KEYS)
        self.assertEqual([key for key, rest in shown if "hidden" not in rest], ["envio"])
        self.assertIn('data-seccion="envio"', html)

    def test_a_section_that_does_not_exist_is_the_index(self):
        response = self.client.get(self.section("nada"))

        self.assertContains(response, 'data-seccion=""')

    def test_every_form_needs_its_token(self):
        strict = Client(enforce_csrf_checks=True)
        sign_in_as_panel_admin(strict)

        self.assertEqual(strict.post(self.section("pedidos"), RULES).status_code, 403)
        self.assertEqual(ShopSettings.objects.count(), 0)

    def test_a_section_without_a_form_takes_no_post(self):
        for key in ("cuenta", "apariencia", "nada", ""):
            with self.subTest(key=key):
                self.assertEqual(self.save(key, {}).status_code, 405)


class StoreDataTests(AjustesTestCase):
    def test_what_is_saved_is_what_the_store_shows(self):
        response = self.save("tienda", STORE)

        self.assertRedirects(response, self.section("tienda"), fetch_redirect_response=False)
        self.assertEqual(self.said(response), ["Listo: la tienda ya muestra estos datos."])
        store = self.client.get(reverse("ventas:landing")).content.decode()
        for text in (
            "tel:+524442715470",
            "https://wa.me/524443181507",
            "hola@example.com",
            "Lunes a viernes",
            "9:00",
            "18:30",
            "Sábados, domingos y festivos, cerrado",
            '"openingHours": "Mo-Fr 09:00-18:30"',
        ):
            with self.subTest(text=text):
                self.assertIn(text, store)
        self.assertNotIn("wa.me/524442715470", store)

    def test_code_typed_in_the_address_is_text_on_the_page_and_for_the_search_engines(self):
        street = '"</script><script>alert(1)</script>'
        self.save("tienda", STORE | {"street": street})

        store = self.client.get(reverse("ventas:landing")).content.decode()
        self.assertNotIn("<script>alert", store)
        block = re.search(r'<script type="application/ld\+json">(.*?)</script>', store, re.S)
        self.assertEqual(json.loads(block.group(1))["address"]["streetAddress"], street)

    def test_it_keeps_who_changed_it(self):
        self.save("tienda", STORE)

        self.assertEqual(StoreProfile.objects.get().updated_by, str(self.admin_id))

    def test_the_form_opens_with_what_the_store_shows_today(self):
        html = self.client.get(self.section("tienda")).content.decode()

        for value in ("444 271 5470", "Agua Marina 110, Manuel J. Othón", "08:00", "17:00"):
            with self.subTest(value=value):
                self.assertIn(f'value="{value}"', html)
        self.assertEqual(len(re.findall(r'name="open_days"[^>]* checked', html)), 6)

    def test_what_a_customer_could_not_use_is_refused(self):
        for field, value, words in (
            ("phone", "271 5470", "10 dígitos"),
            ("whatsapp", "444-ABC-1507", "10 dígitos"),
            ("closes", "07:00", "después de abrir"),
            ("open_days", [], "al menos un día"),
            ("email", "hola", "correo"),
        ):
            with self.subTest(field=field):
                response = self.save("tienda", STORE | {field: value})
                self.assertContains(response, words)
                self.assertContains(response, 'data-seccion="tienda"')
        self.assertEqual(StoreProfile.objects.count(), 0)


class OrderRulesTests(AjustesTestCase):
    def test_the_minimums_go_through_the_door_of_the_store_and_the_rest_to_its_row(self):
        response = self.save("pedidos", RULES)

        self.assertRedirects(response, self.section("pedidos"), fetch_redirect_response=False)
        self.assertEqual(
            self.gateway.minimums, [(Decimal("0"), Decimal("200"), str(self.admin_id))]
        )
        row = ShopSettings.objects.get()
        self.assertEqual(
            (row.order_max_mxn, row.max_line_weight_kg, row.delivery_window_hours),
            (Decimal("15000"), Decimal("25"), 3),
        )
        self.assertEqual((row.checkout_minutes, row.updated_by), (60, str(self.admin_id)))

    def test_it_keeps_the_rules_it_does_not_show(self):
        ShopSettings.objects.create(free_shipping_from_mxn=Decimal("900"))

        self.save("pedidos", RULES)

        self.assertEqual(ShopSettings.objects.get().free_shipping_from_mxn, Decimal("900"))

    def test_rules_that_would_stop_every_order_are_refused(self):
        for field, value, words in (
            ("min_delivery", "20000", "máximo"),
            ("min_pickup", "-1", "0 o más"),
            ("order_max_mxn", "", "obligatorio"),
            ("delivery_window_hours", "0", "entre 1 y 72"),
            ("checkout_minutes", "29", "entre 30"),
        ):
            with self.subTest(field=field):
                self.assertContains(self.save("pedidos", RULES | {field: value}), words)
        self.assertEqual((self.gateway.minimums, ShopSettings.objects.count()), ([], 0))

    def test_when_the_store_refuses_nothing_is_half_saved(self):
        self.gateway.errors["set_store_minimums"] = GatewayError("invalid_amount")

        response = self.save("pedidos", RULES)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.said(response), ["La cantidad no es válida."])
        self.assertEqual(ShopSettings.objects.count(), 0)


class ShippingTests(AjustesTestCase):
    def setUp(self):
        super().setUp()
        self.near = DeliveryZone.objects.create(name="Centro", from_km=0, to_km=3, fee=50)
        self.far = DeliveryZone.objects.create(name="Lejana", from_km=3, to_km=8, fee=90)

    def rings(self, *rows, **more):
        """The rows of the form: (id, name, how far, price, removed)."""
        data = {"zona": [str(number) for number in range(len(rows))], **more}
        for number, (pk, name, to_km, fee, *removed) in enumerate(rows):
            data |= {
                f"zona-{number}-id": pk or "",
                f"zona-{number}-name": name,
                f"zona-{number}-to_km": to_km,
                f"zona-{number}-fee": fee,
            }
            if removed:
                data[f"zona-{number}-quitar"] = "on"
        return data

    def active(self):
        rows = DeliveryZone.objects.filter(is_active=True).order_by("from_km")
        return [(row.name, row.from_km, row.to_km, row.fee) for row in rows]

    def test_each_zone_begins_where_the_one_before_ends(self):
        data = self.rings(
            (self.near.pk, "Centro", "4.5", "60"),
            (self.far.pk, "Lejana", "9", "95"),
            ("", "Orilla", "14", "150"),
            ("", "", "", ""),
        )
        response = self.save("envio", data)

        self.assertRedirects(response, self.section("envio"), fetch_redirect_response=False)
        self.assertEqual(
            self.active(),
            [
                ("Centro", Decimal("0"), Decimal("4.5"), Decimal("60")),
                ("Lejana", Decimal("4.5"), Decimal("9"), Decimal("95")),
                ("Orilla", Decimal("9"), Decimal("14"), Decimal("150")),
            ],
        )
        self.assertEqual(self.active()[0][0], DeliveryZone.objects.get(pk=self.near.pk).name)

    def test_a_removed_zone_is_kept_off_and_the_next_one_closes_the_gap(self):
        self.save(
            "envio",
            self.rings(
                (self.near.pk, "Centro", "3", "50", True), (self.far.pk, "Lejana", "8", "90")
            ),
        )

        self.assertEqual(self.active(), [("Lejana", Decimal("0"), Decimal("8"), Decimal("90"))])
        self.assertFalse(DeliveryZone.objects.get(pk=self.near.pk).is_active)

    def test_free_shipping_is_a_switch_with_an_amount(self):
        rows = ((self.near.pk, "Centro", "3", "50"),)
        self.save("envio", self.rings(*rows, gratis="on", free_shipping_from_mxn="900"))
        self.assertEqual(ShopSettings.current().free_shipping_from_mxn, Decimal("900"))

        self.save("envio", self.rings(*rows, free_shipping_from_mxn="900"))
        self.assertIsNone(ShopSettings.current().free_shipping_from_mxn)

    def test_more_zones_than_fit_are_refused_and_none_is_lost(self):
        before = self.active()
        many = [("", f"Zona {number}", str(number), "50") for number in range(1, 42)]

        self.assertContains(self.save("envio", self.rings(*many)), "Caben 40 zonas")
        self.assertEqual(self.active(), before)

        # The empty row the page always adds at the end is not one more zone.
        self.save("envio", self.rings(*many[:40], ("", "", "", "")))
        self.assertEqual(len(self.active()), 40)

    def test_zones_that_make_no_sense_are_refused_and_nothing_moves(self):
        before = self.active()
        good = (self.near.pk, "Centro", "3", "50")
        for rows, more, words in (
            ((good, (self.far.pk, "Lejana", "3", "90")), {}, "misma distancia"),
            ((good, (self.far.pk, "", "8", "90")), {}, "nombre"),
            ((good, (self.far.pk, "Lejana", "8", "-1")), {}, "0 o más"),
            ((good, (self.far.pk, "Lejana", "abc", "90")), {}, "kilómetros"),
            ((good,), {"gratis": "on", "free_shipping_from_mxn": ""}, "desde cuánto"),
            (((999, "Ajena", "3", "50"),), {}, "ya no existe"),
        ):
            with self.subTest(words=words):
                self.assertContains(self.save("envio", self.rings(*rows, **more)), words)
                self.assertEqual(self.active(), before)


class LookAndAccountTests(AjustesTestCase):
    def test_the_look_is_chosen_with_two_drawings(self):
        html = self.client.get(self.section("apariencia")).content.decode()

        choices = re.findall(r'name="superficie" value="(\w+)" aria-pressed="(\w+)"', html)
        self.assertEqual(choices, [("vidrio", "true"), ("solido", "false")])
        self.assertIn(f'name="next" value="{self.section("apariencia")}"', html)

    def test_the_account_can_leave_from_here(self):
        html = self.client.get(self.section("cuenta")).content.decode()

        account = html[html.index('id="aj-cuenta"') :]
        self.assertIn(f'action="{reverse("panel:salir")}"', account)


class DollarCalculatorTests(AjustesTestCase):
    def test_the_headline_is_what_a_dollar_is_charged_at(self):
        html = self.client.get(self.section("dolares")).content.decode()

        self.assertRegex(html, r'class="aj-tasa"><strong>\$18\.13</strong>')
        self.assertRegex(html, r"<dt>Tasa registrada</dt><dd>\$18\.50</dd>")

    def test_a_rate_no_dollar_has_had_is_refused(self):
        for rate in ("0.01", "4.99", "50.01", "1850"):
            with self.subTest(rate=rate):
                response = self.save("dolares", {"rate": rate})

                self.assertContains(
                    response, "Un dólar vale entre $5 y $50. Revisa lo que escribiste."
                )
                self.assertEqual(self.gateway.manual_rates, [])

    def test_the_calculator_uses_the_rate_the_store_charges_with(self):
        html = self.client.get(self.section("dolares")).content.decode()

        fx = self.gateway.current_fx()
        self.assertIn(f'data-aj-cambio="{fx["house_rate"]}"', html)
        self.assertIn(f'data-aj-margen="{fx["buffer_pct"]}"', html)

    def test_without_a_rate_there_is_nothing_to_calculate(self):
        self.gateway.fx = None

        self.assertNotContains(self.client.get(self.section("dolares")), "data-aj-cambio")


class StoreProfileTests(AjustesTestCase):
    def test_the_ticket_of_the_counter_uses_the_same_phone(self):
        self.save("tienda", STORE | {"phone": "444 000 1122"})

        self.assertContains(self.client.get(reverse("ventas:nueva")), "+52 444 000 1122")

    def test_the_minimums_shown_are_those_in_force(self):
        StoreSettings.objects.create(min_order_pickup=Decimal("80"), min_order_delivery=0)

        html = self.client.get(self.section("pedidos")).content.decode()

        self.assertIn("Sin mínimo a domicilio", html)
        self.assertRegex(html, r'name="min_pickup"[^>]* value="80(\.00)?"')

    def test_the_hours_are_times_and_not_words(self):
        self.save("tienda", STORE)

        row = StoreProfile.objects.get()
        self.assertEqual((row.opens, row.closes), (datetime.time(9), datetime.time(18, 30)))
        self.assertEqual((row.open_days, row.whatsapp), ("12345", "4443181507"))
