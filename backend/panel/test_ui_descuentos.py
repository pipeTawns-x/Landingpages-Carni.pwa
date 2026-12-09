"""UI tests of Descuentos (/panel/descuentos/), round 2 of the redesign.

The page keeps its form and its list (panel/test_descuentos.py) and becomes an operating view:
the form and the list side by side on a desktop, a count of what is running and what is coming,
the running discounts first, and an empty state that shows an example and says it is one.
"""

import re
from datetime import timedelta

from panel.test_descuentos import FORBIDDEN_IN_HTML, DiscountsTestCase


def list_section(html):
    return re.search(r'<section[^>]*aria-labelledby="lista-titulo".*?</section>', html, flags=re.S)


class DescuentosUiTests(DiscountsTestCase):
    def html(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_the_list_counts_running_and_scheduled_discounts(self):
        self.create()
        self.create(
            product=self.store["molida"].pk,
            starts_on=(self.today + timedelta(days=3)).isoformat(),
            ends_on=(self.today + timedelta(days=4)).isoformat(),
        )

        text = re.sub(r"<[^>]+>", "", list_section(self.html()).group(0))

        self.assertIn("1 vigente", text)
        self.assertIn("1 programado", text)

    def test_running_discounts_come_before_scheduled_ones(self):
        self.create(
            product=self.store["molida"].pk,
            starts_on=(self.today + timedelta(days=3)).isoformat(),
            ends_on=(self.today + timedelta(days=4)).isoformat(),
        )
        self.create()

        section = list_section(self.html()).group(0)

        self.assertLess(section.index("Vigente"), section.index("Programado"))

    def test_without_discounts_it_shows_an_example_that_says_it_is_one(self):
        section = list_section(self.html()).group(0)

        self.assertIn("Todavía no hay descuentos.", section)
        self.assertIn('data-example="true"', section)
        self.assertIn("Ejemplo", section)

    def test_with_discounts_there_is_no_example(self):
        self.create()

        self.assertNotIn('data-example="true"', self.html())

    def test_on_a_desktop_the_form_and_the_list_sit_side_by_side(self):
        self.assertRegex(
            self.html(), r'<div class="[^"]*lg:grid-cols-\[minmax\(0,2fr\)_minmax\(0,3fr\)\]'
        )

    def test_it_still_has_no_script_or_inline_style(self):
        self.create()
        html = self.html()

        for forbidden in FORBIDDEN_IN_HTML:
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, html)
