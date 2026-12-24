"""A number typed the way the panel writes it (ventas/numeros.py)."""

from decimal import Decimal

from django import forms
from django.test import SimpleTestCase

from inventory.forms import PackageForm, ProductForm
from panel.views_compras import LotForm, PurchaseForm, StockCountForm
from panel.views_descuentos import PromotionForm
from ventas.forms import CartLineForm
from ventas.numeros import AmountField, ungroup


class TypedNumberTests(SimpleTestCase):
    def test_the_commas_of_the_thousands_and_the_sign_go_away(self):
        for typed, plain in (
            ("20,000", "20000"),
            (" $1,250.50 ", "1250.50"),
            ("1,234,567", "1234567"),
            ("150", "150"),
            ("$ 80", "80"),
        ):
            with self.subTest(typed=typed):
                self.assertEqual(ungroup(typed), plain)

    def test_a_comma_that_is_not_of_thousands_is_never_dropped(self):
        for typed in ("1,5", "20,00", "1,5000", ",500", "0,750", "1.5,000"):
            with self.subTest(typed=typed):
                self.assertEqual(ungroup(typed), typed)
                with self.assertRaises(forms.ValidationError):
                    AmountField().clean(typed)

    def test_what_is_not_text_is_left_alone(self):
        self.assertIsNone(ungroup(None))
        self.assertEqual(AmountField().clean(Decimal("3.5")), Decimal("3.5"))

    def test_a_sale_by_amount_takes_the_commas_too(self):
        form = CartLineForm({"mode": "money", "amount": "1,500"})

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["amount"], Decimal("1500"))

    def test_the_forms_of_the_inventory_take_them(self):
        fields = (
            (ProductForm, "price_per_kg"),
            (ProductForm, "stock"),
            (PackageForm, "price_per_kg"),
            (PurchaseForm, "qty"),
            (PurchaseForm, "total_cost"),
            (LotForm, "total_cost"),
            (StockCountForm, "new_stock"),
            (PromotionForm, "value"),
        )
        for form, name in fields:
            with self.subTest(form=form.__name__, field=name):
                self.assertEqual(form.base_fields[name].to_python("1,300"), Decimal("1300"))
