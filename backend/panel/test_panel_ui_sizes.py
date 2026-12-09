"""UI tests of the "Tamaños y precios por pieza" block of the product form (S13, round 3).

Eduardo: «una pieza de tal gramaje cuesta tanto». The block lists the sizes of a kilo product that
sells by piece, adds, changes and removes them. The price is never an input: it is the server's
weight times price per kilo, rounded to the step. Every action is its own form, outside the form
of the product (a form cannot sit inside another), and each one posts with the CSRF token.
"""

import re

from django.urls import reverse

from inventory.test_sizes import SizesCase
from ventas.models import ProductSize

TITLE = "Tamaños y precios por pieza"


def block(html):
    match = re.search(r'<section[^>]*aria-labelledby="tamanos-titulo".*?</section>', html, re.S)
    return match.group(0) if match else ""


class SizesBlockTests(SizesCase):
    def page(self, product=None):
        product = product or self.product
        response = self.client.get(reverse("inventory:update", args=[product.pk]))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_the_block_lists_each_size_with_its_server_price(self):
        self.add()  # 340 g at $779/kg to the peso: $265.00 (the server's number).

        section = block(self.page())

        self.assertIn(TITLE, section)
        self.assertRegex(section, r"340\s*g")
        self.assertIn("$265.00", section)

    def test_the_sizes_come_lightest_first(self):
        self.add(grams="500")
        self.add(grams="340")

        grams = re.findall(r'data-size-grams="(\d+)"', block(self.page()))

        self.assertEqual(grams, ["340", "500"])

    def test_the_price_shown_is_text_and_only_the_fixed_price_is_typed(self):
        self.add()

        section = block(self.page())

        self.assertNotRegex(section, r'name="(price|price_per_kg)"')
        names = sorted(set(re.findall(r'<(?:input|select)[^>]*name="([^"]+)"', section)))
        self.assertEqual(
            names, ["csrfmiddlewaretoken", "fixed_price", "grams", "label", "rounding_step"]
        )

    def test_a_fixed_price_is_typed_as_decimal_text_not_a_number_with_exponents(self):
        add = re.findall(r"<form[^>]*>.*?</form>", block(self.page()), re.S)[-1]
        field = re.search(r'<input[^>]*name="fixed_price"[^>]*>', add).group(0)

        self.assertIn('type="text"', field)
        self.assertIn('inputmode="decimal"', field)
        self.assertNotIn("required", field)

    def test_the_label_is_optional_and_limited_to_forty_characters(self):
        add = re.findall(r"<form[^>]*>.*?</form>", block(self.page()), re.S)[-1]
        field = re.search(r'<input[^>]*name="label"[^>]*>', add).group(0)

        self.assertIn('maxlength="40"', field)
        self.assertNotIn("required", field)

    def test_a_fixed_price_shows_as_the_price_with_its_label_and_a_tag(self):
        self.add(grams="340", label="Chico", fixed_price="350")

        row = block(self.page())

        self.assertIn("Chico", row)
        self.assertRegex(row, r"340\s*g")
        self.assertIn("$350.00", row)
        self.assertIn("precio fijo", row)
        self.assertNotIn("calculado del precio por kg", row)

    def test_a_size_without_a_fixed_price_says_it_is_calculated(self):
        self.add(grams="340")

        row = block(self.page())

        self.assertIn("$265.00", row)
        self.assertIn("calculado del precio por kg", row)
        self.assertNotIn("precio fijo", row)

    def test_the_change_form_is_prefilled_with_all_four_values(self):
        self.add(grams="340", label="Chico", fixed_price="350", rounding_step="0.50")
        change = re.findall(r"<form[^>]*>.*?</form>", block(self.page()), re.S)[0]

        for name, value in (("grams", "340"), ("label", "Chico"), ("fixed_price", "350.00")):
            with self.subTest(field=name):
                field = re.search(rf'<input[^>]*name="{name}"[^>]*>', change).group(0)
                self.assertIn(f'value="{value}"', field)
        self.assertIn('<option value="0.50" selected>', change)

    def test_a_size_without_label_or_fixed_price_leaves_those_fields_empty(self):
        self.add(grams="340")
        change = re.findall(r"<form[^>]*>.*?</form>", block(self.page()), re.S)[0]

        for name in ("label", "fixed_price"):
            with self.subTest(field=name):
                field = re.search(rf'<input[^>]*name="{name}"[^>]*>', change).group(0)
                self.assertIn('value=""', field)

    def test_the_rounding_says_it_only_counts_without_a_fixed_price(self):
        self.add()

        self.assertIn("Redondeo (solo si no escribes precio)", block(self.page()))

    def test_each_action_is_its_own_form_with_the_csrf_token(self):
        self.add()
        size = ProductSize.objects.get()
        section = block(self.page())
        forms = re.findall(r"<form[^>]*>.*?</form>", section, re.S)
        actions = [re.search(r'action="([^"]+)"', form).group(1) for form in forms]

        self.assertEqual(
            actions,
            [
                reverse("inventory:size_update", args=[self.product.pk, size.pk]),
                reverse("inventory:size_delete", args=[self.product.pk, size.pk]),
                reverse("inventory:size_add", args=[self.product.pk]),
            ],
        )
        for form in forms:
            self.assertIn('method="post"', form)
            self.assertIn('name="csrfmiddlewaretoken"', form)

    def test_the_block_sits_outside_the_form_of_the_product(self):
        self.add()
        html = self.page()
        start = html.index('<form method="post" class="flex flex-col gap-5')
        end = html.index("</form>", start)

        self.assertNotIn("tamanos", html[start:end])
        self.assertGreater(html.index(TITLE), end)

    def test_the_change_form_is_prefilled_and_the_step_is_selected(self):
        self.add(rounding_step="0.50", grams="340")
        section = block(self.page())
        change = re.findall(r"<form[^>]*>.*?</form>", section, re.S)[0]

        self.assertRegex(change, r'name="grams"[^>]*value="340"|value="340"[^>]*name="grams"')
        self.assertRegex(change, r'<option value="0\.50" selected>A 50 centavos</option>')

    def test_the_grams_field_carries_the_limits_of_the_server(self):
        add = re.findall(r"<form[^>]*>.*?</form>", block(self.page()), re.S)[-1]
        field = re.search(r'<input[^>]*name="grams"[^>]*>', add).group(0)

        for attribute in ('type="number"', 'min="1"', 'max="50000"', 'step="1"', "required"):
            with self.subTest(attribute=attribute):
                self.assertIn(attribute, field)
        self.assertIn('inputmode="numeric"', field)

    def test_the_rounding_choices_are_the_four_steps_of_the_server(self):
        add = re.findall(r"<form[^>]*>.*?</form>", block(self.page()), re.S)[-1]

        options = re.findall(r'<option value="([^"]+)"[^>]*>([^<]+)</option>', add)

        self.assertEqual(
            options,
            [
                ("0.01", "Al centavo"),
                ("0.10", "A 10 centavos"),
                ("0.50", "A 50 centavos"),
                ("1.00", "Al peso"),
            ],
        )

    def test_every_control_has_a_label_and_the_buttons_name_their_size(self):
        self.add()
        section = block(self.page())

        for control in re.findall(r'<(?:input|select)[^>]*id="([^"]+)"', section):
            with self.subTest(control=control):
                self.assertIn(f'for="{control}"', section)
        self.assertIn('aria-label="Guardar el tamaño de 340 g"', section)
        self.assertIn('aria-label="Quitar el tamaño de 340 g"', section)

    def test_an_inactive_size_says_so(self):
        self.add()
        ProductSize.objects.update(is_active=False)

        self.assertIn("inactivo", block(self.page()))

    def test_a_product_without_sizes_says_how_to_add_the_first(self):
        section = block(self.page())

        self.assertIn("Todavía no hay tamaños", section)
        self.assertIn('action="' + reverse("inventory:size_add", args=[self.product.pk]), section)

    def test_the_kilo_derived_line_gives_way_to_the_sizes(self):
        with_sizes = self.page()
        self.assertIn("data-piece-price", with_sizes)  # No sizes yet: the derived line stays.
        self.add()

        self.assertNotIn("data-piece-price", self.page())

    def test_a_product_that_does_not_sell_by_piece_gets_a_hint_and_no_forms(self):
        plain = self.create_product("Chorizo", sells_by_piece="", avg_piece_weight_kg="")

        section = block(self.page(plain))

        self.assertIn("Activa", section)
        self.assertIn("Se vende por pieza", section)
        self.assertNotIn("<form", section)

    def test_the_create_page_tells_to_save_the_product_first(self):
        html = self.client.get(reverse("inventory:create")).content.decode()
        section = block(html)

        self.assertIn(TITLE, section)
        self.assertNotIn("<form", section)
        self.assertIn("Guarda el producto", section)

    def test_a_refused_size_shows_the_server_message_on_the_page(self):
        self.add()

        response = self.add()  # The same weight again.

        self.assertContains(response, "Ese gramaje ya existe en este producto.")


class SpecFieldsetLayoutTests(SizesCase):
    def test_the_piece_switch_clears_the_floated_legend_so_it_is_not_squeezed_on_a_phone(self):
        html = self.client.get(reverse("inventory:update", args=[self.product.pk])).content.decode()
        legend = html.index("Especificación de corte (opcional)")
        following = html[legend : legend + 600]

        # The legend floats at full width; whatever follows it has to clear it, or the browser
        # lays the switch beside it in a column a few characters wide (seen at 500 px).
        self.assertRegex(following, r'<div class="clear-both[^"]*"')
