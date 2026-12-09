"""The category tiles name their icon by the symbol of the site's sprite, never a Bootstrap class.

One icon library per page (hallmark gate 30): the template draws `<use href="#i-{{ icono }}">`
from parciales/_iconos.html, so the view sends plain names.
"""

import re

from django.test import SimpleTestCase

from ventas.views.landing import CATEGORY_PRESENTATION, FALLBACK_PRESENTATION

ICON_NAMES = {
    "carnes-rojas": "flame",
    "cortes-especiales": "star",
    "cerdo": "pig",
    "pollo": "drumstick",
    "embutidos": "sausage",
    "preparadas": "basket",
    "ofertas": "tag",
    "merch": "bag",
    "otros": "box",
}


class CategoryIconTests(SimpleTestCase):
    def test_every_category_sends_a_plain_icon_name(self):
        self.assertEqual(
            {slug: icon for slug, (icon, _) in CATEGORY_PRESENTATION.items()}, ICON_NAMES
        )
        self.assertEqual(FALLBACK_PRESENTATION[0], "shop")

    def test_no_bootstrap_class_reaches_the_context(self):
        for icon, _ in [*CATEGORY_PRESENTATION.values(), FALLBACK_PRESENTATION]:
            with self.subTest(icon=icon):
                self.assertNotIn("bi-", icon)
                self.assertRegex(icon, re.compile(r"^[a-z]+$"))
