"""The example store in Docker: who may open it, and that no version floats."""

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import skipUnless

from django.http import Http404, HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings

REPO = Path(__file__).resolve().parents[2]
DOCKER = REPO / ".devcontainer"


class WhoMayOpenTheExampleTests(SimpleTestCase):
    def answer(self, address):
        from config.urls_preview import LoopbackOnlyMiddleware

        request = RequestFactory().get("/", REMOTE_ADDR=address)
        return LoopbackOnlyMiddleware(lambda _request: HttpResponse("ok"))(request)

    def refused(self, *addresses):
        for address in addresses:
            with self.subTest(address=address), self.assertRaises(Http404):
                self.answer(address)

    def test_only_this_computer_by_default(self):
        self.assertEqual(self.answer("127.0.0.1").status_code, 200)
        self.refused("172.18.0.1", "192.168.1.20", "")

    @override_settings(PREVIEW_GATEWAY="172.18.0.1")
    def test_in_docker_only_its_gateway_is_added(self):
        self.assertEqual(self.answer("127.0.0.1").status_code, 200)
        self.assertEqual(self.answer("172.18.0.1").status_code, 200)
        self.refused("172.18.0.7", "192.168.1.20", "")


class GatewaySettingTests(SimpleTestCase):
    def load(self, gateway):
        with tempfile.TemporaryDirectory() as folder:
            return subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import config.settings_preview as s; print(s.PREVIEW_GATEWAY)",
                ],
                cwd=REPO / "backend",
                env={
                    "PATH": os.environ.get("PATH", ""),
                    "CARNI_PREVIEW_DB": f"{folder}/preview.sqlite3",
                    "CARNI_PREVIEW_GATEWAY": gateway,
                },
                capture_output=True,
                text=True,
                check=False,
            )

    def test_it_takes_the_private_address_of_a_docker_network(self):
        self.assertEqual(self.load("172.18.0.1").stdout.strip(), "172.18.0.1")

    def test_it_refuses_a_public_address_and_anything_else(self):
        for gateway in ("8.8.8.8", "0.0.0.0", "cualquiera"):
            with self.subTest(gateway=gateway):
                loaded = self.load(gateway)

                self.assertNotEqual(loaded.returncode, 0)
                self.assertIn("CARNI_PREVIEW_GATEWAY must be", loaded.stderr)


@skipUnless((REPO / "render.yaml").exists(), "the image of the store does not carry these files")
class FixedVersionsTests(SimpleTestCase):
    def test_python_is_the_same_in_docker_on_render_and_on_the_computer(self):
        store = (DOCKER / "tienda.Dockerfile").read_text()
        render = (REPO / "render.yaml").read_text()

        self.assertEqual(
            {
                re.search(r"^FROM python:([\d.]+)-", store, re.M)[1],
                re.search(r"PYTHON_VERSION\s+value: ([\d.]+)", render)[1],
            },
            {(REPO / "backend" / ".python-version").read_text().strip()},
        )

    def test_every_image_is_pinned_by_its_digest(self):
        for name in ("Dockerfile", "tienda.Dockerfile"):
            for image in re.findall(r"^FROM (\S+)", (DOCKER / name).read_text(), re.M):
                with self.subTest(file=name, image=image):
                    self.assertRegex(image, r"@sha256:[0-9a-f]{64}$")

    def test_no_key_enters_the_image_of_the_store(self):
        ignored = (DOCKER / "tienda.Dockerfile.dockerignore").read_text().split("\n")

        self.assertEqual([line for line in ignored if line and line[0] != "#"][0], "*")
        self.assertLessEqual({"**/.env", "**/.env.*", "**/.venv"}, set(ignored))
