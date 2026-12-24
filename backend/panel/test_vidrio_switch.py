"""The glass switch of the panel: a POST (no JavaScript) that keeps the surface in the session.

Eduardo, 2026-12-10: the panel is light Liquid Glass with dark text; a switch turns the glass off
into solid shaded surfaces, "white or beige, whichever passes AA better". The choice lives in the
session (`panel_superficie`: `vidrio` or `solido`) and `panel/base.html` marks the document with
`data-superficie`, which `vidrio.css` reads. The contrast tests below measure the surfaces of that
stylesheet, so they follow it if it changes.
"""

import re
from pathlib import Path

from django.contrib.staticfiles import finders
from django.test import Client
from django.urls import reverse

from ventas.tests.support import SalesTestCase

SESSION_KEY = "panel_superficie"


def luminance(hex_colour):
    if len(hex_colour) == 4:  # "#fff" is "#ffffff"
        hex_colour = "#" + "".join(digit * 2 for digit in hex_colour[1:])
    channels = [int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(first, second):
    bright, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (bright + 0.05) / (dark + 0.05)


def css():
    return Path(finders.find("panel/vidrio.css")).read_text(encoding="utf-8")


def block(source, selector):
    """Return the declarations of the first rule whose selector line is exactly `selector`."""
    found = re.search(re.escape(selector) + r" \{(.*?)\n\}", source, re.S)
    assert found, selector
    return found.group(1)


def properties(declarations):
    return dict(re.findall(r"(--[\w-]+):\s*([^;]+);", declarations))


class SwitchViewTests(SalesTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("panel:superficie")

    def test_the_url_is_under_the_panel(self):
        self.assertEqual(self.url, "/panel/vidrio/")

    def test_a_page_starts_with_glass_and_marks_the_document(self):
        html = self.client.get(reverse("panel:inicio")).content.decode()

        self.assertRegex(html, r'<html [^>]*data-superficie="vidrio"')

    def test_posting_solido_keeps_it_in_the_session_and_goes_back_to_next(self):
        response = self.client.post(
            self.url, {"superficie": "solido", "next": reverse("orders:board")}
        )

        self.assertRedirects(response, reverse("orders:board"), fetch_redirect_response=False)
        self.assertEqual(self.client.session[SESSION_KEY], "solido")
        html = self.client.get(reverse("panel:inicio")).content.decode()
        self.assertRegex(html, r'<html [^>]*data-superficie="solido"')

    def test_posting_vidrio_again_restores_the_glass(self):
        self.client.post(self.url, {"superficie": "solido"})
        self.client.post(self.url, {"superficie": "vidrio"})

        self.assertEqual(self.client.session[SESSION_KEY], "vidrio")

    def test_without_next_it_goes_to_inicio(self):
        response = self.client.post(self.url, {"superficie": "solido"})

        self.assertRedirects(response, reverse("panel:inicio"), fetch_redirect_response=False)

    def test_a_value_that_is_not_one_of_the_two_is_refused_and_changes_nothing(self):
        response = self.client.post(self.url, {"superficie": "neon"})

        self.assertEqual(response.status_code, 400)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_next_never_leaves_the_site(self):
        for target in (
            "https://evil.example/panel/",
            "//evil.example/panel/",
            "javascript:alert(1)",
            "/\\evil.example",
        ):
            with self.subTest(next=target):
                response = self.client.post(self.url, {"superficie": "solido", "next": target})

                self.assertRedirects(
                    response, reverse("panel:inicio"), fetch_redirect_response=False
                )

    def test_a_get_is_refused(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_someone_without_a_panel_session_is_sent_to_the_bridge_and_nothing_is_stored(self):
        anonymous = Client()

        response = anonymous.post(self.url, {"superficie": "solido"})

        self.assertRedirects(response, reverse("panel:acceso"), fetch_redirect_response=False)
        self.assertNotIn(SESSION_KEY, anonymous.session)

    def test_the_csrf_token_is_required(self):
        strict = Client(enforce_csrf_checks=True)
        strict.cookies = self.client.cookies

        response = strict.post(self.url, {"superficie": "solido"})

        self.assertEqual(response.status_code, 403)


class SwitchMarkupTests(SalesTestCase):
    def html(self):
        return self.client.get(reverse("panel:inicio")).content.decode()

    def test_it_is_a_switch_button_with_a_visible_label_in_the_sidebar_footer(self):
        html = self.html()
        sidebar = re.search(r"<aside.*?</aside>", html, re.S).group(0)
        footer = sidebar[sidebar.index("</nav>") :]

        found = re.search(r'<button [^>]*role="switch"[^>]*>(.*?)</button>', footer, re.S)
        self.assertIsNotNone(found)
        self.assertIn('aria-checked="true"', found.group(0))
        self.assertIn('type="submit"', found.group(0))
        self.assertIn("Vidrio", re.sub(r"<[^>]+>", " ", found.group(1)))

    def test_aria_checked_is_false_when_the_glass_is_off(self):
        self.client.post(reverse("panel:superficie"), {"superficie": "solido"})

        html = self.html()

        self.assertEqual(html.count('role="switch"'), html.count('aria-checked="false"'))
        self.assertIn('name="superficie" value="vidrio"', html)


class SolidSurfaceTests(SalesTestCase):
    """Solid surfaces: the switch, a reduced-transparency system or a missing backdrop-filter."""

    TEXTS = (
        "--color-text",
        "--color-text-muted",
        "--color-red-text",
        "--color-sand",
        "--color-success",
        "--color-danger",
    )
    SURFACES = ("--color-surface-1", "--color-surface-2", "--color-surface-3")

    def test_every_text_reads_on_every_solid_surface_that_ships(self):
        tokens = properties(block(css(), ":root"))
        tokens |= properties(block(css(), 'html[data-superficie="solido"]'))

        for text in self.TEXTS:
            for surface in self.SURFACES:
                with self.subTest(text=text, surface=surface):
                    self.assertGreaterEqual(contrast(tokens[text], tokens[surface]), 4.5)


class GlassSurfaceTests(SalesTestCase):
    """Light Liquid Glass with dark text over the visible photos."""

    def test_the_colour_tokens_of_the_frame_are_dark_text_on_light_surfaces(self):
        tokens = properties(block(css(), ":root"))

        self.assertLess(luminance(tokens["--color-text"]), 0.05)
        self.assertLess(luminance(tokens["--color-text-muted"]), 0.1)
        self.assertGreater(luminance(tokens["--color-bg"]), 0.7)

    def test_button_position_padding_and_font_live_in_the_components_layer(self):
        # Plain CSS outside a layer beats every Tailwind utility (a `px-3` could not shrink it).
        source = css()
        unlayered = re.sub(r"@layer components \{.*?\n\}", "", source, flags=re.S)
        rule = re.search(r"\n\.boton-vidrio \{(.*?)\n\}", unlayered, re.S).group(1)

        for forbidden in ("position:", "padding", "font:", "display:"):
            with self.subTest(property=forbidden):
                self.assertNotIn(forbidden, rule)
        self.assertRegex(
            source, r"@layer components \{[^@]*?\.boton-vidrio \{[^}]*padding[^}]*font"
        )
