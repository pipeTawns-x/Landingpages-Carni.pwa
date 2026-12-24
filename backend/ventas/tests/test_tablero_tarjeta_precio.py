"""The price on a board card is never clipped: the chip beside it shrinks, the price does not."""

from pathlib import Path

from django.contrib.staticfiles import finders
from django.test import SimpleTestCase


class CardPriceStylesTests(SimpleTestCase):
    def css(self):
        return Path(finders.find("panel/operaciones.css")).read_text(encoding="utf-8")

    def test_the_price_never_shrinks_and_the_chip_beside_it_can(self):
        css = self.css()

        self.assertRegex(css, r"\.tp \.tabular-nums\s*\{[^}]*flex:\s*none")
        self.assertRegex(css, r"\.tp \.chip\s*\{[^}]*min-width:\s*0")
