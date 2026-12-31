"""Tests of the sign-in / sign-up page as the real accessweb.html painted by Django.

The template is `ventas/acceso.html`.

The page keeps the design of accessweb.html (Don Carlos, one card, one slide between the two
forms) and is built mobile first. The sign-in logic is not part of this slice: Supabase Auth keeps
running from the browser through `static/tienda/acceso.js`, so the markup below has to keep the ids,
the `data-*` attributes and the field names that script reads. What these tests pin is that contract
plus the visual side: Don Carlos paints before the script loads, the fields autofill, motion is
opt-in, and the CSP that only admits 'self' holds (no inline style or script, no CDN).
"""

import json
import re
from html.parser import HTMLParser
from pathlib import Path

from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import reverse

from ventas.negocio import NEGOCIO
from ventas.tests.support import make_store

ROOT = Path(settings.BASE_DIR).parent
BUILT = Path(settings.BASE_DIR) / "static" / "vite"
STYLES = ROOT / "css" / "pages" / "acceso-page.css"
TEMPLATE = "ventas/acceso.html"
FORMS = {
    "form-ingresar",
    "form-registro",
    "form-recuperar",
    "form-nueva",
    "form-codigo",
    "form-verificar",
    "form-telefono",
}


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def named(self, name):
        return [attrs for tag, attrs in self.tags if tag == name]


def parse(html):
    parser = Tags()
    parser.feed(html)
    return parser


def squeeze(html):
    return re.sub(r"\s+", " ", html)


class AccesoPageTests(TestCase):
    def page(self, **query):
        return self.client.get(reverse("ventas:acceso"), query)

    def html(self, **query):
        return self.page(**query).content.decode()

    # --- The template and the frame -----------------------------------------------------------

    def test_the_page_is_its_own_template_with_the_shared_header_and_footer(self):
        response = self.page()

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, TEMPLATE)
        self.assertTemplateNotUsed(response, "ventas/tienda/acceso.html")
        for partial in ("_cabecera", "_pie", "_buscar"):
            self.assertTemplateUsed(response, f"ventas/parciales/{partial}.html")
        html = response.content.decode()
        self.assertRegex(html, r'<header class="main-header site-header" id="mainHeader"')
        self.assertIn("<title>Acceso", html)
        self.assertEqual(len(re.findall(r"<h1[ >]", html)), 1)
        self.assertRegex(html, r'<body class="[^"]*\bacceso-page\b[^"]*"[^>]*data-server-store')

    # --- The contract with static/tienda/acceso.js --------------------------------------------

    def test_the_markup_keeps_what_the_sign_in_script_reads(self):
        html = self.html()
        tags = parse(html)
        raiz = next(a for a in tags.named("div") if a.get("id") == "acceso")

        self.assertEqual(raiz.get("data-modo"), "ingresar")
        self.assertIn("hidden", raiz, "the forms stay hidden until the script has its handlers")
        for name in (
            "data-supabase-url",
            "data-supabase-key",
            "data-supabase-js",
            "data-sesion-url",
            "data-panel-url",
            "data-tienda-url",
        ):
            self.assertTrue(raiz.get(name), name)
        ids = {a.get("id") for _, a in tags.tags if a.get("id")}
        self.assertTrue({"acceso-aviso", "form-ingresar", "form-registro"} <= ids)

        # The ways of switching (the switch on top, the link under each form, the sliding panel
        # and the way back from recovering a password) live INSIDE #acceso: the script only looks
        # for them there.
        inside = html[html.index('id="acceso"') :]
        self.assertEqual(len(re.findall(r'data-accion="ver-registro"', inside)), 3)
        self.assertEqual(len(re.findall(r'data-accion="ver-ingresar"', inside)), 5)
        self.assertEqual(len(re.findall(r"data-error", inside)), 7)

        fields = {
            "form-ingresar": {"email", "password"},
            "form-registro": {
                "full_name",
                "email",
                "phone",
                "password",
                "password_confirm",
                "terms",
                "newsletter",
            },
        }
        for form_id, expected in fields.items():
            block = re.search(rf'<form id="{form_id}".*?</form>', html, flags=re.DOTALL).group(0)
            self.assertEqual(
                set(re.findall(r'<input[^>]*\bname="([^"]+)"', block)), expected, form_id
            )
            self.assertIn('type="submit"', block)

    def test_the_forms_never_send_a_password_by_themselves(self):
        # The search dialog of the shared header has its own form (a GET): not these two.
        forms = [f for f in parse(self.html()).named("form") if f.get("id") in FORMS]
        self.assertEqual(len(forms), 7)
        for form in forms:
            self.assertEqual(form.get("method"), "post")
            self.assertIn("novalidate", form)
            self.assertEqual(form.get("action"), reverse("ventas:acceso"))

    # --- Six-digit codes, SMS and captcha -----------------------------------------------------

    def form(self, html, form_id):
        return re.search(rf'<form id="{form_id}".*?</form>', html, flags=re.DOTALL).group(0)

    def root(self, html):
        return next(a for a in parse(html).named("div") if a.get("id") == "acceso")

    def test_signing_in_with_a_code_is_one_press_away_from_the_password(self):
        html = self.html()

        self.assertIn('data-accion="ver-codigo"', self.form(html, "form-ingresar"))
        self.assertIn('name="destino"', self.form(html, "form-codigo"))

    def test_the_code_is_one_field_the_phone_can_fill_by_itself(self):
        block = self.form(self.html(), "form-verificar")
        (field,) = parse(block).named("input")

        self.assertEqual(field.get("name"), "code")
        self.assertEqual(field.get("autocomplete"), "one-time-code")
        self.assertEqual(field.get("inputmode"), "numeric")
        # No maxlength: it would cut a code pasted with spaces before the script cleans it.
        self.assertNotIn("maxlength", field)
        self.assertEqual(block.count("<i></i>"), 6)
        for part in ("data-reenviar", "data-volver", "data-cambiar-numero", "data-pasos"):
            self.assertIn(part, block)

    def test_every_new_form_has_its_error_line_and_its_fields_point_to_it(self):
        html = self.html()
        for name in ("codigo", "verificar", "telefono"):
            block = self.form(html, f"form-{name}")
            (line,) = [a for a in parse(block).named("p") if "data-error" in a]
            self.assertEqual((line.get("id"), line.get("role")), (f"{name}-error", "alert"))
            for field in parse(block).named("input"):
                self.assertEqual(field["aria-describedby"].split()[0], f"{name}-error")

    def test_every_form_that_sends_something_has_a_place_for_the_captcha(self):
        html = self.html()
        for name in ("ingresar", "registro", "recuperar", "codigo", "verificar"):
            self.assertIn("data-captcha", self.form(html, f"form-{name}"), name)

    def test_without_keys_there_is_no_sms_no_captcha_and_no_sample_mailbox(self):
        html = self.html()
        root = self.root(html)

        self.assertEqual(root.get("data-sms"), "")
        self.assertEqual(root.get("data-captcha-key"), "")
        self.assertEqual(root.get("data-buzon"), "")
        codigo = self.form(html, "form-codigo")
        self.assertIn("Correo electrónico", codigo)
        self.assertNotIn("teléfono", codigo)
        self.assertEqual(parse(codigo).named("input")[0].get("type"), "email")

    @override_settings(
        SMS_CODES=True,
        TURNSTILE_SITE_KEY="1x00000000000000000000AA",
        CARNI_BUZON="http://127.0.0.1:8025",
    )
    def test_with_the_keys_the_page_offers_sms_and_runs_the_captcha(self):
        html = self.html()
        root = self.root(html)

        self.assertEqual(root.get("data-sms"), "si")
        self.assertEqual(root.get("data-captcha-key"), "1x00000000000000000000AA")
        self.assertEqual(root.get("data-buzon"), "http://127.0.0.1:8025")
        self.assertIn("Correo o teléfono", self.form(html, "form-codigo"))
        self.assertIn('href="http://127.0.0.1:8025"', self.form(html, "form-verificar"))

    @override_settings(CARNI_LOGIN_SERVICE="http://login:9999", ALLOWED_HOSTS=["localhost"])
    def test_the_local_sign_in_service_is_reached_on_the_address_being_visited(self):
        response = self.client.get(reverse("ventas:acceso"), HTTP_HOST="localhost:8051")

        self.assertEqual(
            self.root(response.content.decode())["data-supabase-url"], "http://localhost:8051"
        )

    # --- Don Carlos and the first paint -------------------------------------------------------

    def test_don_carlos_paints_before_the_script_loads(self):
        html = self.html()
        tags = parse(html)
        images = {
            a["src"]: a for a in tags.named("img") if a.get("src", "").startswith("/img/mascota/")
        }

        login = images["/img/mascota/don-carlos-login.webp"]
        register = images["/img/mascota/don-carlos-register.webp"]
        self.assertEqual((login["width"], login["height"]), ("640", "768"))
        self.assertEqual((register["width"], register["height"]), ("640", "640"))
        self.assertTrue(login.get("alt") and register.get("alt"))
        # The pose on screen is the largest element of the first view: eager, with priority.
        self.assertNotEqual(login.get("loading"), "lazy")
        self.assertEqual(login.get("fetchpriority"), "high")
        self.assertEqual(register.get("loading"), "lazy")
        # Outside the hidden root, so it does not wait for Supabase to load.
        self.assertLess(html.index("don-carlos-login.webp"), html.index('id="acceso"'))

    def test_a_card_is_reserved_before_the_forms_show_so_nothing_jumps(self):
        html = self.html()

        self.assertRegex(html, r'class="acceso__ranura"')
        self.assertLess(html.index("acceso__ranura"), html.index('id="acceso"'))

    # --- Forms: autofill, labels, the show-password control -----------------------------------

    def test_every_field_has_its_label_and_the_right_autocomplete(self):
        html = self.html()
        tags = parse(html)
        labels = set(re.findall(r'<label[^>]*\bfor="([^"]+)"', html))
        by_name = {}
        for attrs in tags.named("input"):
            if attrs.get("type") in {"checkbox", "hidden"}:
                continue
            self.assertIn(attrs.get("id"), labels, f"no label for {attrs.get('name')}")
            by_name.setdefault(attrs["name"], []).append(attrs)

        for attrs in by_name["email"]:
            self.assertEqual(attrs.get("autocomplete"), "username")
            self.assertEqual(attrs.get("type"), "email")
            self.assertEqual(attrs.get("spellcheck"), "false")
        sign_in_password, sign_up_password, new_password = by_name["password"]
        self.assertEqual(new_password.get("autocomplete"), "new-password")
        self.assertEqual(sign_in_password.get("autocomplete"), "current-password")
        self.assertEqual(sign_up_password.get("autocomplete"), "new-password")
        self.assertEqual(by_name["password_confirm"][0].get("autocomplete"), "new-password")
        self.assertEqual(by_name["full_name"][0].get("autocomplete"), "name")
        phone = by_name["phone"][0]
        self.assertEqual((phone.get("type"), phone.get("inputmode")), ("tel", "numeric"))
        self.assertEqual(phone.get("autocomplete"), "tel-national")

    def test_each_password_field_has_a_show_password_button(self):
        html = self.html()
        buttons = [a for a in parse(html).named("button") if "data-ver-clave" in a]

        self.assertEqual(len(buttons), 5)
        for button in buttons:
            self.assertEqual(button.get("type"), "button")
            self.assertTrue(button.get("aria-label"))
            self.assertTrue(button.get("aria-controls"))
            self.assertNotIn(
                "aria-pressed", button, "the label changes, so it is not a toggle button"
            )

    def test_there_is_no_login_that_goes_nowhere(self):
        html = self.html()

        self.assertNotIn('href="#"', html)
        for network in ("google", "facebook", "twitter"):
            self.assertNotIn(f"{network}Login", html)

    # --- Notices and the missing key ----------------------------------------------------------

    def test_the_notices_follow_the_address(self):
        self.assertIn("Cerraste tu sesión.", self.html(salir="1"))
        html = self.html(admin="true")
        self.assertIn("Acceso solo para personal autorizado.", html)
        self.assertIn('data-admin="true"', html)

    def test_without_the_publishable_key_the_page_says_it_is_not_configured(self):
        with override_settings(SUPABASE_PUBLISHABLE_KEY=""):
            response = self.page()

        self.assertEqual(response.status_code, 503)
        self.assertContains(response, "El acceso no está disponible", status_code=503)
        self.assertNotContains(response, 'id="acceso"', status_code=503)

    def test_without_javascript_it_says_so(self):
        match = re.search(r"<noscript>(.*?)</noscript>", self.html(), flags=re.DOTALL)

        self.assertIsNotNone(match)
        self.assertIn("JavaScript", match.group(1))

    def test_every_error_line_has_an_id_and_the_fields_of_its_form_point_to_it(self):
        html = self.html()

        for form_id, error_id in (
            ("form-ingresar", "ingresar-error"),
            ("form-registro", "registro-error"),
        ):
            block = re.search(rf'<form id="{form_id}".*?</form>', html, flags=re.DOTALL).group(0)
            lines = [a for a in parse(block).named("p") if "data-error" in a]
            self.assertEqual([a.get("id") for a in lines], [error_id], form_id)
            self.assertEqual(lines[0].get("role"), "alert")
            fields = parse(block).named("input")
            self.assertTrue(fields)
            for attrs in fields:
                described = attrs.get("aria-describedby", "").split()
                self.assertEqual(described[0], error_id, f"{form_id}: {attrs.get('name')}")
                if attrs.get("type") != "checkbox":
                    # The live check of the field speaks in its own line too.
                    self.assertEqual(described[1:], [f"{attrs['id']}-ayuda"])

    def test_a_fluid_switch_on_top_changes_between_ingresar_and_registrarse(self):
        html = self.html()
        inside = html[html.index('id="acceso"') :]
        switch = inside[inside.index('class="acceso__switch"') : inside.index("</div>")]

        self.assertRegex(switch, r'role="group" aria-label="[^"]+"')
        self.assertRegex(switch, r'data-accion="ver-ingresar" data-switch="ingresar">Ingresar<')
        self.assertRegex(switch, r'data-accion="ver-registro" data-switch="registro">Registrarse<')
        self.assertLess(inside.index("acceso__switch"), inside.index('id="form-ingresar"'))

    def test_every_text_field_has_a_floating_label_and_a_live_check_line(self):
        html = self.html()
        for attrs in parse(html).named("input"):
            if (
                attrs.get("id", "").startswith(("ingresar-", "registro-"))
                and attrs.get("type") != "checkbox"
            ):
                with self.subTest(field=attrs["id"]):
                    self.assertEqual(attrs.get("placeholder"), " ")
                    label = rf'<label class="acceso-campo__etiqueta" for="{attrs["id"]}">'
                    self.assertRegex(html, label)
                    self.assertRegex(
                        html,
                        rf'<span class="acceso-campo__ayuda" id="{attrs["id"]}-ayuda" '
                        r'data-ayuda aria-live="polite">',
                    )
        source = (ROOT / "src/acceso/server-acceso.ts").read_text()
        self.assertIn("wireLiveChecks", source)
        self.assertIn("aria-invalid", source)

    def test_a_revealed_password_is_not_spellchecked_nor_capitalized(self):
        fields = [
            a
            for a in parse(self.html()).named("input")
            if a.get("name") in {"password", "password_confirm"}
        ]

        self.assertEqual(len(fields), 5)
        for attrs in fields:
            self.assertEqual(attrs.get("spellcheck"), "false", attrs["id"])
            self.assertEqual(attrs.get("autocapitalize"), "none", attrs["id"])
            self.assertEqual(attrs.get("autocorrect"), "off", attrs["id"])

    def test_the_preload_of_the_pose_only_ships_when_the_pose_paints(self):
        preload = r'<link rel="preload"[^>]*don-carlos-login'

        self.assertEqual(len(re.findall(preload, self.html())), 1)
        with override_settings(SUPABASE_PUBLISHABLE_KEY=""):
            self.assertEqual(re.findall(preload, self.page().content.decode()), [])

    # --- CSP 'self': scripts, styles, no CDN --------------------------------------------------

    def test_nothing_runs_or_styles_inline_and_nothing_comes_from_a_cdn(self):
        html = self.html()
        tags = parse(html)

        self.assertNotIn("<style", html)
        for _, attrs in tags.tags:
            self.assertNotIn("style", attrs)
            self.assertEqual([n for n in attrs if n.startswith("on")], [])
        for script in tags.named("script"):
            self.assertTrue(script.get("src"), "no inline script")
            self.assertRegex(script["src"], r"^/static/(vite|tienda)/")
        for host in ("googleapis", "gstatic", "jsdelivr", "fontawesome", "unpkg", "cdnjs"):
            self.assertNotIn(host, html)
        modules = [s["src"] for s in tags.named("script") if s.get("type") == "module"]
        self.assertTrue(any("/static/vite/assets/auth" in src for src in modules), modules)
        self.assertTrue(
            any(re.search(r"/static/tienda/acceso(\.[0-9a-f]+)?\.js$", s) for s in modules)
        )

    def test_the_built_css_writes_bootstrap_before_the_page(self):
        manifest = json.loads((BUILT / ".vite" / "manifest.json").read_text())
        entry = manifest["src/entry/auth.tsx"]
        built = "\n".join((BUILT / name).read_text() for name in entry.get("css", []))

        self.assertIn(".acceso__ranura", built, "run npm run build:django")
        self.assertLess(built.rindex(".bi-"), built.index(".acceso__ranura"))

    def test_the_sign_up_password_meter_is_heard_once_per_level(self):
        html = self.page().content.decode()
        meter = re.search(r'<div class="acceso-medidor"[^>]*>.*?</div>', html, flags=re.DOTALL)

        self.assertIsNotNone(meter)
        block = meter.group(0)
        self.assertIn('data-medidor="registro-clave"', block)
        self.assertEqual(block.count("<i></i>"), 4)
        self.assertRegex(block, r'data-medidor-texto[^>]*aria-live="polite"')
        # It sits in the sign-up field, after the live line, and the sign-in form has none.
        sign_up = re.search(r'<form id="form-registro".*?</form>', html, flags=re.DOTALL).group(0)
        sign_in = re.search(r'<form id="form-ingresar".*?</form>', html, flags=re.DOTALL).group(0)
        self.assertIn("acceso-medidor", sign_up)
        self.assertNotIn("acceso-medidor", sign_in)
        self.assertIn("wireStrengthMeter", (ROOT / "src/acceso/server-acceso.ts").read_text())


class AccesoStylesTests(TestCase):
    """Motion is opt-in: the page is complete and still without it."""

    def css(self):
        return STYLES.read_text(encoding="utf-8")

    def test_every_keyframes_and_slide_lives_inside_a_motion_preference_block(self):
        css = self.css()

        self.assertIn("@media (prefers-reduced-motion: no-preference)", css)
        self.assertIn("@media (prefers-reduced-motion: reduce)", css)
        outside = re.sub(
            r"@media \(prefers-reduced-motion: (no-preference|reduce)\)\s*"
            r"\{(?:[^{}]|\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\})*\}",
            "",
            css,
        )
        self.assertNotIn("@keyframes", outside)
        self.assertNotRegex(outside, r"animation\s*:")

    def test_only_compositor_properties_move(self):
        css = self.css()

        for frame in re.findall(r"@keyframes[^{]+\{((?:[^{}]|\{[^{}]*\})*)\}", css):
            self.assertNotRegex(frame, r"\b(width|height|top|left|right|bottom|margin|padding)\s*:")
        self.assertNotIn("transition: all", css)
        self.assertNotIn("will-change", css)

    def test_the_two_column_field_grid_waits_for_75rem(self):
        css = self.css()
        wide = (
            r"@media \(min-width: 75rem\)\s*\{\s*\.acceso__dos\s*"
            r"\{\s*grid-template-columns:\s*1fr 1fr;\s*\}\s*\}"
        )

        self.assertRegex(css, wide)
        self.assertNotRegex(re.sub(wide, "", css), r"\.acceso__dos\s*\{[^}]*grid-template-columns")

    def test_on_the_wide_card_the_pose_never_outgrows_its_half(self):
        self.assertRegex(
            self.css(),
            r"\.acceso__pose,\s*\.acceso__pose--registro\s*\{[^}]*inline-size:\s*100%;"
            r"[^}]*object-fit:\s*contain;[^}]*object-position:\s*50% 100%",
        )

    def test_it_is_written_mobile_first(self):
        css = self.css()

        self.assertNotRegex(css, r"@media \((max-width|max-height)")
        self.assertRegex(css, r"@media \(min-width: 64rem\)")

    def test_the_keyboard_ring_on_the_dark_panel_is_cream(self):
        css = self.css()
        red = re.search(r"([^{}]*)\{[^}]*outline:\s*3px solid var\(--acceso-rojo\)[^}]*\}", css)

        self.assertIsNotNone(red)
        self.assertNotIn("acceso__panel", red.group(1), "a red ring on dark red is 1.7:1")
        self.assertRegex(
            css,
            r"\.acceso__panel button:focus-visible\s*\{[^}]*"
            r"outline:\s*3px solid var\(--acceso-crema\)",
        )

    def test_the_old_pose_leaves_before_the_new_one_enters(self):
        css = self.css()

        self.assertRegex(
            css,
            r"\.acceso__pose\s*\{\s*transition:\s*opacity 130ms "
            r"[^;]*visibility 0s linear 130ms[^;]*;",
        )
        self.assertRegex(css, r"acceso__pose--registro\s*\{\s*transition-delay:\s*130ms;")

    def test_the_reduced_motion_fade_wins_over_the_sheet_wide_rule(self):
        css = self.css()
        reduce = css[css.rindex("@media (prefers-reduced-motion: reduce)") :]

        self.assertRegex(reduce, r"#acceso > form\s*\{[^}]*animation-duration:\s*180ms !important")

    def test_nothing_animates_over_the_lcp_image_and_the_entrance_keeps_the_ceiling(self):
        css = self.css()

        self.assertNotIn("acceso-tarjeta", css)
        self.assertRegex(
            css, r"animation:\s*acceso-mascota 480ms var\(--ease-out-strong\) 80ms both"
        )
        # The looping spinner of the sending state (acceso-giro) is not an entrance.
        for ms in re.findall(r"animation:\s*(?!acceso-giro)[\w-]+ (\d+)ms", css):
            self.assertLessEqual(int(ms), 480)
        self.assertIn("--acceso-sans: var(--font-sans);", css)

    # --- L11: the boutique behind the page, never an orange or sand stage ----------------------

    def test_the_stage_is_transparent_and_no_orange_or_sand_is_left(self):
        css = self.css()

        self.assertRegex(css, r"\.acceso\s*\{[^}]*background:\s*transparent")
        self.assertNotRegex(css, r"(?i)naranja|arena|#d4561b|#b3401a|#e0c18d")
        self.assertNotRegex(css, r"linear-gradient\(to bottom, var\(--acceso")


def header_of(html):
    start = html.index("<header")
    return html[start : html.index("</header>", start)]


def menu_of(html):
    start = html.index('id="site-menu"')
    return html[start : html.index('id="site-contact"', start)]


def contact_of(html):
    start = html.index('id="site-contact"')
    return html[start : html.index("</ul>", start)]


PUBLIC_PAGES = ("/", "/productos/", "/acceso/")


class SharedHeaderTests(TestCase):
    """One header on every public page (S19.3, S19.4, #3439 §2-3): `parciales/_cabecera.html`.

    Left: menu and search. Centre: the wordmark. Right: contact, account and the cart with its
    count. The menu, the contact panel and the search are native popovers opened by
    `popovertarget`, so they work without script and under the CSP 'self'. No weather.
    """

    @classmethod
    def setUpTestData(cls):
        cls.store = make_store()

    def page(self, url="/acceso/"):
        return self.client.get(url).content.decode()

    def test_every_public_page_paints_the_same_partials(self):
        for url in PUBLIC_PAGES:
            with self.subTest(url=url):
                response = self.client.get(url)
                for partial in ("_cabecera", "_iconos", "_pie", "_buscar"):
                    self.assertTemplateUsed(response, f"ventas/parciales/{partial}.html")

    def test_the_header_has_menu_and_search_left_wordmark_centre_contact_account_cart_right(self):
        for url in PUBLIC_PAGES:
            with self.subTest(url=url):
                header = header_of(self.page(url))
                order = [
                    header.index(marker)
                    for marker in (
                        "site-header__zone--left",
                        'id="menuToggle"',
                        'id="searchBtn"',
                        "site-header__zone--center",
                        'class="site-header__wordmark" href="/"',
                        "site-header__zone--right",
                        'id="contactBtn"',
                        'href="/acceso/"',
                        'id="cartBtn"',
                    )
                ]
                self.assertEqual(order, sorted(order))
                self.assertRegex(header, r'id="menuToggle" popovertarget="site-menu"')
                self.assertRegex(header, r'id="searchBtn" popovertarget="site-search"')
                self.assertRegex(header, r'id="contactBtn" popovertarget="site-contact"')

    def test_the_header_is_the_same_markup_on_every_page(self):
        def normal(text):
            text = text.replace(' aria-controls="bolsa"', "")
            return squeeze(text).replace(" main-header--over-media", "")

        reference = normal(header_of(self.page("/acceso/")))
        for url in ("/", "/productos/"):
            with self.subTest(url=url):
                self.assertEqual(normal(header_of(self.page(url))), reference)

    def test_there_is_no_weather_and_the_icons_are_line_icons_of_one_sprite(self):
        for url in PUBLIC_PAGES:
            with self.subTest(url=url):
                html = self.page(url)
                header = header_of(html)
                self.assertNotIn("weather", html)
                self.assertNotIn("clima", html.lower())
                self.assertEqual(html.count('id="site-icons"'), 1)
                self.assertNotIn("bi bi-", header)
                for icon in ("i-search", "i-contact", "i-user", "i-cart"):
                    self.assertIn(f'<use href="#{icon}">', header)

    def test_every_icon_of_the_page_comes_from_the_one_sprite(self):
        # One icon library per page (hallmark gate 30): no Bootstrap Icons font left, and every
        # <use> points at a symbol the sprite defines.
        for url in PUBLIC_PAGES:
            with self.subTest(url=url):
                html = self.page(url)
                self.assertNotIn("bi bi-", html)
                symbols = set(re.findall(r'<symbol id="([\w-]+)"', html))
                used = set(re.findall(r'<use href="#([\w-]+)">', html))
                self.assertTrue(used)
                self.assertLessEqual(used, symbols)

    def test_header_and_panels_carry_no_inline_style_or_handler(self):
        html = self.page("/")
        shell = html[html.index('id="site-icons"') : html.index('id="contenido"')]
        search = html[html.index('id="site-search"') :]
        for part in (shell, search[: search.index("</form>")]):
            self.assertNotIn("style=", part)
            self.assertNotRegex(part, r"\son[a-z]+=")

    def test_the_menu_is_one_full_screen_popover_with_its_close_and_the_categories(self):
        html = self.page("/productos/")
        menu = menu_of(html)

        self.assertEqual(html.count('id="site-menu"'), 1)
        self.assertRegex(html, r'<div class="site-menu" id="site-menu" popover aria-label="[^"]+"')
        self.assertRegex(
            menu,
            r'popovertarget="site-menu" popovertargetaction="hide" '
            r'aria-label="Cerrar el menú"',
        )
        self.assertIn("site-header__burger--x", menu)
        links = ("/", "/productos/", "/acceso/", "/#sobre-nosotros", "/#preguntas")
        for href in links:
            with self.subTest(href=href):
                self.assertIn(f'href="{href}"', menu)
        # On phones the header keeps only menu, search and cart, so Contacto opens its panel from
        # the menu (the panel's «Contáctanos» row leads to /#contacto).
        self.assertIn('popovertarget="site-contact">Contacto</button>', menu)
        self.assertIn(f'href="/productos/?category={self.store["meat"].pk}"', menu)
        self.assertIn(">Res<", menu)
        self.assertRegex(menu, r'href="/productos/" class="site-menu__link" aria-current="page"')

    def test_the_contact_panel_has_phone_email_whatsapp_contact_section_and_faq(self):
        for url in PUBLIC_PAGES:
            with self.subTest(url=url):
                contact = contact_of(self.page(url))
                self.assertIn(f'href="{NEGOCIO["telefono_href"]}"', contact)
                self.assertIn('href="mailto:contacto@carniceriasenmisericordia.com"', contact)
                self.assertIn(f'href="{NEGOCIO["whatsapp_href"]}"', contact)
                self.assertRegex(contact, r'href="/#contacto"[^>]*>.*Contáctanos')
                self.assertRegex(contact, r'href="/#preguntas"[^>]*>.*Preguntas frecuentes')

    def test_the_search_drops_under_the_bar_as_a_get_form_with_live_suggestions(self):
        html = self.page()
        search = html[html.index('id="site-search"') :]

        self.assertEqual(html.count('id="site-search"'), 1)
        self.assertRegex(html, r'<div class="site-search" id="site-search" popover ')
        self.assertIn(f'data-search-endpoint="{reverse("ventas:buscar")}"', search)
        self.assertRegex(search, r'<form [^>]*action="/productos/" method="get" role="search"')
        self.assertRegex(search, r'<input [^>]*type="search" name="q"')
        self.assertIn("data-search-results", search)
        self.assertRegex(search, r'data-search-status aria-live="polite"')

    def test_the_cart_counts_and_only_points_at_the_drawer_where_there_is_one(self):
        html = self.page()

        self.assertRegex(html, r'id="cartBtn" aria-label="Carrito">')
        self.assertNotIn('aria-controls="bolsa"', html)
        self.assertNotIn('id="bolsa"', html)
        self.assertIn('aria-controls="bolsa"', self.page("/productos/"))

    def test_the_bar_floats_only_over_the_film_of_the_landing(self):
        self.assertRegex(
            self.page("/"), r'<header class="main-header site-header main-header--over-media"'
        )
        for url in ("/productos/", "/acceso/"):
            with self.subTest(url=url):
                html = self.page(url)
                self.assertRegex(html, r'<header class="main-header site-header" id="mainHeader"')
                self.assertNotIn("main-header--over-media", html)

    def test_the_footer_keeps_its_contact_section_and_the_links(self):
        html = self.page()
        footer = html[html.index("<footer") :]

        self.assertIn(NEGOCIO["telefono_href"], footer)
        self.assertIn(NEGOCIO["whatsapp_href"], footer)
        self.assertIn("mailto:contacto@carniceriasenmisericordia.com", footer)
        for href in ("/#preguntas", "/privacidad/"):
            with self.subTest(href=href):
                self.assertIn(f'href="{href}"', footer)

    def test_the_shell_script_and_boutique_come_from_the_build_entries(self):
        html = self.page()
        manifest = json.loads((BUILT / ".vite" / "manifest.json").read_text())
        entry = manifest["src/entry/auth.tsx"]

        self.assertRegex(html, r'<script [^>]*src="/static/vite/assets/auth-[\w-]+\.js"')
        self.assertIn("src/acceso/server-acceso.ts", entry["dynamicImports"])
        source = (ROOT / "src/acceso/server-acceso.ts").read_text()
        self.assertIn("initSiteShell", source)
        self.assertIn("initEmbers", source)
        self.assertNotIn("header.js", source)
        for url in PUBLIC_PAGES:
            with self.subTest(url=url):
                # L11: the access page shares the boutique scene with the shop pages.
                self.assertRegex(self.page(url), r"<body [^>]*data-boutique")
