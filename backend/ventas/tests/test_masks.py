"""Tests of the masks: a phone never shows more than its last four digits."""

from django.test import SimpleTestCase

from ventas.masks import MASK, mask_phone


class MaskPhoneTests(SimpleTestCase):
    def test_a_phone_shows_its_last_four_digits_however_it_is_written(self):
        for phone in ("4441234567", "444 123 4567", "+52 (444) 123-4567"):
            with self.subTest(phone=phone):
                self.assertEqual(mask_phone(phone), f"{MASK} 4567")

    def test_a_phone_of_four_digits_or_fewer_shows_only_the_mask(self):
        for phone in ("4567", "67", "4-5"):
            with self.subTest(phone=phone):
                self.assertEqual(mask_phone(phone), MASK)

    def test_a_missing_phone_shows_a_dash(self):
        for phone in (None, "", "   ", "sin teléfono"):
            with self.subTest(phone=phone):
                self.assertEqual(mask_phone(phone), "—")
