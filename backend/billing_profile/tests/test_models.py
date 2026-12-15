"""billing_profile.BillingProfile: a user and an Address."""

from django.contrib.auth import get_user_model
from django.db.models import ProtectedError
from django.test import TestCase

from address.models import Address
from billing_profile.models import BillingProfile


class BillingProfileTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("cajero")
        cls.address = Address.objects.create(
            street="Av. Carranza 100",
            city="San Luis Potosí",
            state="San Luis Potosí",
            country="México",
            postal_code="78000",
        )

    def test_it_is_a_user_and_an_address_and_nothing_else(self):
        names = [
            field.name for field in BillingProfile._meta.concrete_fields if not field.primary_key
        ]

        self.assertEqual(names, ["user", "address"])
        self.assertIs(BillingProfile._meta.get_field("user").related_model, get_user_model())
        self.assertIs(BillingProfile._meta.get_field("address").related_model, Address)

    def test_the_profile_reaches_its_user_and_its_address_and_back(self):
        profile = BillingProfile.objects.create(user=self.user, address=self.address)

        profile = BillingProfile.objects.get(pk=profile.pk)

        self.assertEqual(profile.user, self.user)
        self.assertEqual(profile.address, self.address)
        self.assertEqual(list(self.address.billingprofile_set.all()), [profile])
        self.assertEqual(list(self.user.billingprofile_set.all()), [profile])

    def test_an_address_that_a_profile_uses_cannot_be_deleted(self):
        # Fiscal data: removing an address must not silently remove the profile that invoices to it.
        BillingProfile.objects.create(user=self.user, address=self.address)

        with self.assertRaises(ProtectedError):
            self.address.delete()

        self.assertTrue(BillingProfile.objects.exists())

    def test_deleting_the_user_deletes_the_profile_of_that_user_only(self):
        other = get_user_model().objects.create_user("otro-cajero")
        BillingProfile.objects.create(user=self.user, address=self.address)
        kept = BillingProfile.objects.create(user=other, address=self.address)

        self.user.delete()

        self.assertEqual(list(BillingProfile.objects.all()), [kept])
