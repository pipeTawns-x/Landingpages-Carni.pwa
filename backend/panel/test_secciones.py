"""Tests of the sections the frame links: Clientes, Ajustes, and the two products in development.

Clientes is the affiliate plan (test_clientes_plan): here, only that it is read. Ajustes shows the
data of the business and writes the exchange rate through the gateway (the Postgres function
decides; the double here applies its range). BuildAds and ProductAds are one page that says they
are under development, with Don Carlos building something, and Publicidad is gone: it answers 404.
"""

import re
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from unittest import mock

from django.contrib.messages import get_messages
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from panel.tests import sign_in_as_panel_admin
from ventas.negocio import HORARIO, NEGOCIO
from ventas.services import GatewayError, GatewayUnavailable
from ventas.tests.support import FakeGateway, without_scene_script

FORBIDDEN_IN_HTML = ("<script", "<style", " style=", " onclick=", " onchange=", "javascript:")


class FxGateway(FakeGateway):
    """The double of the settings page: a store with a known rate and no products."""

    def __init__(self):
        super().__init__(
            {}, fx={"rate": Decimal("18.50"), "buffer_pct": Decimal("2.00"), "age_days": 0}
        )


def assert_clean(test, html):
    html = without_scene_script(html)
    for forbidden in FORBIDDEN_IN_HTML:
        test.assertNotIn(forbidden, html, forbidden)


class SectionAccessTests(TestCase):
    NAMES = ("panel:clientes", "panel:ajustes", "panel:buildads", "panel:productads")

    def test_the_paths_are_the_ones_of_the_contract(self):
        self.assertEqual(reverse("panel:clientes"), "/panel/clientes/")
        self.assertEqual(reverse("panel:ajustes"), "/panel/ajustes/")
        self.assertEqual(reverse("panel:buildads"), "/panel/buildads/")
        self.assertEqual(reverse("panel:productads"), "/panel/productads/")

    def test_an_anonymous_visitor_is_sent_to_the_access_bridge(self):
        for name in self.NAMES:
            with self.subTest(name=name):
                response = self.client.get(reverse(name))

                self.assertRedirects(
                    response, reverse("panel:acceso"), fetch_redirect_response=False
                )

    def test_publicidad_is_gone(self):
        sign_in_as_panel_admin(self.client)

        self.assertEqual(self.client.get("/panel/publicidad/").status_code, 404)

    def test_inventario_is_still_guarded_and_read_only(self):
        sign_in_as_panel_admin(self.client)

        path = reverse("panel:inventario")
        self.assertEqual(path, "/panel/inventario/")
        self.assertEqual(self.client.post(path).status_code, 405)
        anonymous = self.client_class().get(path)
        self.assertRedirects(anonymous, reverse("panel:acceso"), fetch_redirect_response=False)

    def test_the_current_one_is_marked(self):
        sign_in_as_panel_admin(self.client)

        html = self.client.get(reverse("panel:asistente")).content.decode()
        sidebar = re.search(r"<aside.*?</aside>", html, flags=re.DOTALL).group(0)

        self.assertRegex(sidebar, r'href="/panel/asistente/" aria-current="page"')
        self.assertNotRegex(sidebar, r'href="/panel/inventario/" aria-current')


class InDevelopmentTests(TestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)

    def test_each_product_names_itself_and_says_it_is_under_development(self):
        for name, product in (("panel:buildads", "BuildAds"), ("panel:productads", "ProductAds")):
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                html = response.content.decode()

                self.assertTemplateUsed(response, "panel/proximamente.html")
                self.assertEqual(
                    re.findall(r"<h1[^>]*>(.*?)</h1>", html, flags=re.DOTALL)[0].strip(), product
                )
                self.assertEqual(
                    re.findall(r"<h2[^>]*>(.*?)</h2>", html, flags=re.DOTALL)[0].strip(),
                    "Página en desarrollo",
                )
                self.assertNotContains(response, "Próximamente")

    def test_don_carlos_is_building_something_above_the_line_and_he_does_not_move(self):
        # Eduardo: a static picture of Don Carlos building something, centred, and under it
        # "Página en desarrollo". No animation.
        for name in ("panel:buildads", "panel:productads"):
            with self.subTest(name=name):
                html = self.client.get(reverse(name)).content.decode()
                page = html.split("<main", 1)[1].split("</main>")[0]
                picture = re.search(r"<img[^>]*>", page).group(0)

                self.assertLess(page.index("<img"), page.index("Página en desarrollo"))
                self.assertIn("panel/don-carlos-armando", picture)
                self.assertIn("2x", picture)
                self.assertRegex(picture, r'alt="Don Carlos[^"]+"')
                # The room of the picture is kept while it loads.
                self.assertRegex(picture, r'width="\d+"')
                self.assertRegex(picture, r'height="\d+"')
                self.assertNotIn("animate-", page)

    def test_the_picture_exists_in_both_sizes_and_is_light(self):
        for name, limit in (
            ("panel/don-carlos-armando.webp", 60_000),
            ("panel/don-carlos-armando@2x.webp", 120_000),
        ):
            with self.subTest(name=name):
                path = finders.find(name)

                self.assertIsNotNone(path)
                self.assertLess(Path(path).stat().st_size, limit)


class ClientesTests(TestCase):
    def setUp(self):
        sign_in_as_panel_admin(self.client)
        self.url = reverse("panel:clientes")

    def test_a_post_is_refused(self):
        self.assertEqual(self.client.post(self.url).status_code, 405)


class AjustesTests(TestCase):
    def setUp(self):
        self.admin_id = sign_in_as_panel_admin(self.client)
        self.gateway = FxGateway()
        patcher = mock.patch("ventas.services.get_gateway", return_value=self.gateway)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.url = reverse("panel:ajustes")
        self.dollars = f"{self.url}?seccion=dolares"

    def post(self, rate):
        return self.client.post(self.dollars, {"rate": rate})

    def test_it_shows_the_data_of_the_store(self):
        response = self.client.get(self.url)

        for text in (
            NEGOCIO["nombre"],
            NEGOCIO["telefono"],
            NEGOCIO["direccion"][0],
            HORARIO["dias"],
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_it_shows_the_rate_and_the_buffer(self):
        response = self.client.get(self.url)

        self.assertContains(response, "18.50")
        self.assertContains(response, "2.00")

    def test_settings_identify_the_mode_provider_and_observation_date_from_the_effective_rate(self):
        for source, mode, provider in (
            ("manual", "Manual", "Captura del administrador"),
            ("banxico", "Automático", "Banco de México"),
            ("fallback", "Automático", "Fuente de respaldo"),
        ):
            with self.subTest(source=source):
                observation = {
                    **self.gateway.current_fx(),
                    "source": source,
                    "fetched_on": date(2026, 11, 16),
                }
                with mock.patch.object(self.gateway, "current_fx", return_value=observation):
                    response = self.client.get(self.url)
                self.assertContains(response, f"<dd>{mode}</dd>", html=True)
                self.assertContains(response, f"<dd>{provider}</dd>", html=True)
                self.assertContains(response, "16/11/2026")

    def test_settings_show_when_the_rate_was_updated_in_mexico_city_time(self):
        # 17:42 UTC is 11:42 in Mexico City (UTC-6, no daylight saving time since 2022).
        observation = {
            **self.gateway.current_fx(),
            "fetched_on": date(2026, 11, 30),
            "updated_at": datetime(2026, 11, 30, 17, 42, tzinfo=UTC),
        }

        with mock.patch.object(self.gateway, "current_fx", return_value=observation):
            response = self.client.get(self.url)

        self.assertContains(response, "Actualizada el")
        self.assertContains(response, "30/11/2026 11:42")

    def test_a_rate_without_an_update_time_leaves_that_line_out(self):
        observation = {**self.gateway.current_fx(), "updated_at": None}

        with mock.patch.object(self.gateway, "current_fx", return_value=observation):
            response = self.client.get(self.url)

        self.assertNotContains(response, "Actualizada el")

    def test_the_page_says_the_automatic_update_is_not_connected_yet(self):
        response = self.client.get(self.url)

        self.assertContains(
            response,
            "La actualización automática todavía no está conectada: "
            "la tasa se captura aquí a mano.",
        )

    def test_the_notice_goes_away_once_the_automatic_update_is_connected(self):
        with mock.patch("panel.views_ajustes.AUTOMATIC_FX_CONNECTED", True):
            response = self.client.get(self.url)

        self.assertNotContains(response, "todavía no está conectada")

    def test_the_form_does_not_promise_a_connected_automatic_rate_while_it_is_not(self):
        response = self.client.get(self.url)

        self.assertContains(
            response,
            "Cuando la actualización automática esté conectada, la tasa manual mandará sobre "
            "ella mientras no tenga más de cuatro días.",
        )

    def test_without_a_rate_it_says_there_is_none(self):
        self.gateway.fx = None

        self.assertContains(self.client.get(self.url), "Todavía no hay tipo de cambio")

    def test_a_valid_rate_is_saved_and_the_page_is_reloaded_with_a_success_message(self):
        response = self.post("19.25")

        self.assertRedirects(response, self.dollars, fetch_redirect_response=False)
        self.assertEqual(self.gateway.manual_rates, [(Decimal("19.25"), None, str(self.admin_id))])
        self.assertEqual(
            [m.message for m in get_messages(response.wsgi_request)],
            ["Tipo de cambio actualizado."],
        )
        self.assertContains(self.client.get(self.url), "19.25")

    def test_zero_negative_text_and_empty_are_rejected_with_a_spanish_error(self):
        cases = {
            "0": "entre $5 y $50",
            "-3": "entre $5 y $50",
            "abc": "número",
            "": "obligatorio",
            "NaN": "número",
            "Infinity": "número",
            "-Infinity": "número",
            "1001": "entre $5 y $50",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                response = self.post(value)

                self.assertEqual(response.status_code, 200)
                self.assertContains(response, expected)
                self.assertEqual(self.gateway.manual_rates, [])

    def test_a_refusal_of_the_store_is_shown_and_nothing_is_redirected(self):
        self.gateway.errors["set_manual_fx_rate"] = GatewayError("invalid_rate")

        response = self.post("19")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [m.message for m in get_messages(response.wsgi_request)],
            ["El tipo de cambio debe estar entre 0 y 1,000 pesos por dólar."],
        )

    def test_an_unavailable_database_is_shown_and_the_page_still_renders(self):
        self.gateway.errors["set_manual_fx_rate"] = GatewayUnavailable()
        self.gateway.errors["current_fx"] = GatewayUnavailable()

        response = self.post("19")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No se pudo hablar con la base de datos")

    def test_the_rate_cannot_be_read_but_the_page_opens(self):
        self.gateway.errors["current_fx"] = GatewayUnavailable()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, NEGOCIO["nombre"])

    def test_a_visitor_cannot_post_the_rate(self):
        self.client.logout()

        response = self.post("19")

        self.assertRedirects(response, reverse("panel:acceso"), fetch_redirect_response=False)
        self.assertEqual(self.gateway.manual_rates, [])

    def test_ajustes_is_current_in_the_sidebar_and_in_mas(self):
        html = self.client.get(self.url).content.decode()

        self.assertIn('href="/panel/ajustes/" aria-current="page"', html)
        self.assertIn('href="/panel/mas/" aria-current="true"', html)
