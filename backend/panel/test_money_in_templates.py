"""Money reads the same on every page, the store's and the panel's: $1,234.50."""

import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

BACKEND = Path(settings.BASE_DIR)
APPS = ("templates", "ventas/templates")
MONEY = re.compile(r"\$\{\{\s*([^}]+?)\s*\}\}")
GROUPED = re.compile(r'\|floatformat:"-?\dg"')
# What one dollar costs never reaches the thousands.
RATES = ("fx.house_rate", "fx.rate")


class MoneyInTemplatesTests(SimpleTestCase):
    def test_every_amount_separates_its_thousands(self):
        loose = [
            f"{path.relative_to(BACKEND)}: {amount}"
            for app in APPS
            for path in sorted((BACKEND / app).rglob("*.html"))
            for amount in MONEY.findall(path.read_text(encoding="utf-8"))
            if not GROUPED.search(amount) and not amount.startswith(RATES)
        ]

        self.assertEqual(loose, [])
