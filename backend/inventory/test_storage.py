"""Tests for the product-photo address check.

Django no longer uploads anything: the admin's browser puts the photo in the bucket with its own
Supabase session, and Django only accepts the public address of an object of that product.
"""

from django.test import SimpleTestCase, override_settings

from inventory import storage
from inventory.storage import ImageRejected

PREFIX = "http://supabase.test/storage/v1/object/public/product-images/"


@override_settings(SUPABASE_URL="http://supabase.test")
class ProductPhotoUrlTests(SimpleTestCase):
    def test_the_public_prefix_is_the_bucket_of_the_configured_project(self):
        self.assertEqual(storage.public_prefix(), PREFIX)

    def test_a_photo_of_the_same_product_is_accepted_for_each_allowed_type(self):
        for extension in ("jpg", "jpeg", "png", "webp", "avif"):
            with self.subTest(extension=extension):
                url = f"{PREFIX}7/3f2a9c1e-0b44-4c1a-9d1e-2f0c8b7a6d5e.{extension}"
                self.assertEqual(storage.check_product_photo_url(url, 7), url)

    def test_surrounding_spaces_are_trimmed(self):
        url = f"{PREFIX}7/abc.webp"
        self.assertEqual(storage.check_product_photo_url(f"  {url}\n", 7), url)

    def test_a_photo_of_another_product_is_refused(self):
        with self.assertRaisesMessage(ImageRejected, storage.REJECTED_URL):
            storage.check_product_photo_url(f"{PREFIX}8/abc.webp", 7)

    def test_a_new_product_cannot_point_at_the_bucket_yet(self):
        with self.assertRaisesMessage(ImageRejected, storage.SAVE_FIRST):
            storage.check_product_photo_url(f"{PREFIX}7/abc.webp", None)

    def test_addresses_outside_the_bucket_or_with_tricks_are_refused(self):
        for url in (
            "https://evil.example/storage/v1/object/public/product-images/7/abc.webp",
            "http://supabase.test/storage/v1/object/public/otro-bucket/7/abc.webp",
            f"{PREFIX}7/abc.gif",
            f"{PREFIX}7/abc.webp?download=1",
            f"{PREFIX}7/abc.webp#x",
            f"{PREFIX}7/../8/abc.webp",
            f"{PREFIX}7/sub/abc.webp",
            f"{PREFIX}07/abc.webp",
            f"{PREFIX}7/%2e%2e.webp",
            "javascript:alert(1)",
        ):
            with self.subTest(url=url), self.assertRaises(ImageRejected):
                storage.check_product_photo_url(url, 7)

    def test_the_limits_match_the_storage_policy(self):
        self.assertEqual(storage.BUCKET, "product-images")
        self.assertEqual(storage.MAX_BYTES, 5 * 1024 * 1024)
        self.assertEqual(
            storage.ALLOWED_TYPES, ("image/jpeg", "image/png", "image/webp", "image/avif")
        )
