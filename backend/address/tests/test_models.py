"""address.Address: its five fields, each with the length the invoice needs."""

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from address.models import Address

# The fields and their lengths: street 100, city 50, state 50, country 50, postal_code 10.
FIELD_LENGTHS = {"street": 100, "city": 50, "state": 50, "country": 50, "postal_code": 10}

VALID = {
    "street": "Av. Carranza 100",
    "city": "San Luis Potosí",
    "state": "San Luis Potosí",
    "country": "México",
    "postal_code": "78000",
}


class AddressTests(SimpleTestCase):
    def test_it_has_the_five_address_fields_and_nothing_else(self):
        names = [field.name for field in Address._meta.concrete_fields if not field.primary_key]

        # Plus whose it is, which is empty on what staff write.
        self.assertEqual(names, ["account_id", *FIELD_LENGTHS])

    def test_each_field_takes_exactly_its_length(self):
        for name, length in FIELD_LENGTHS.items():
            with self.subTest(field=name):
                self.assertEqual(Address._meta.get_field(name).max_length, length)
                # The length itself is accepted ...
                Address(**{**VALID, name: "x" * length}).clean_fields()
                # ... and one character more is refused, on that field.
                with self.assertRaises(ValidationError) as refused:
                    Address(**{**VALID, name: "x" * (length + 1)}).clean_fields()
                self.assertEqual(list(refused.exception.message_dict), [name])

    def test_every_field_is_required(self):
        for name in FIELD_LENGTHS:
            with self.subTest(field=name):
                with self.assertRaises(ValidationError) as refused:
                    Address(**{**VALID, name: ""}).clean_fields()
                self.assertEqual(list(refused.exception.message_dict), [name])

    def test_its_text_names_the_record_and_never_the_address(self):
        # The text of a record stays in the log of the admin after the record is erased.
        self.assertEqual(str(Address(pk=7, **VALID)), "dirección 7")
