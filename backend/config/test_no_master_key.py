"""Django never holds Supabase's master key.

The service-role key skips every RLS policy of the project. Django used it once to upload product
photos; now the admin's browser uploads with its own session and a Storage policy decides
(supabase/migrations/20261127000001_product_images_admin_upload.sql). These tests fail the moment
the key's name is read again anywhere in the backend or declared for the host.
"""

from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
# Built in two halves so this file does not trip its own search.
MASTER_KEY = "SUPABASE_SERVICE" + "_ROLE_KEY"


class NoMasterKeyTests(SimpleTestCase):
    def test_no_python_file_of_the_backend_names_the_master_key(self):
        offenders = [
            str(path.relative_to(BACKEND_DIR))
            for path in BACKEND_DIR.rglob("*.py")
            if ".venv" not in path.parts and MASTER_KEY in path.read_text(encoding="utf-8")
        ]

        self.assertEqual(offenders, [])

    def test_the_settings_do_not_expose_the_master_key(self):
        self.assertFalse(hasattr(settings, MASTER_KEY))

    def test_the_host_does_not_declare_the_master_key(self):
        self.assertNotIn(MASTER_KEY, (REPO_DIR / "render.yaml").read_text(encoding="utf-8"))
