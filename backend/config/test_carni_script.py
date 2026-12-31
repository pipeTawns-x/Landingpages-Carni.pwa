"""backend/scripts/carni.sh, run against fake tools that only write down what they were asked.

The keys of these tests are invented; the real `.env` of the project is never read.
"""

import os
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

SCRIPT = Path(settings.BASE_DIR) / "scripts" / "carni.sh"
FAKE_DOCKER = """#!/bin/sh
echo "${COMPOSE_PROJECT_NAME:-none}|$PWD|$*" >> "$DOCKER_LOG"
echo "stripe=${CARNI_STRIPE_KEY-} secret=${CARNI_STRIPE_WEBHOOK_SECRET-} sms=${CARNI_SMS-} \\
twilio=${TWILIO_AUTH_TOKEN-} own_env=${COMPOSE_DISABLE_ENV_FILE-}" > "$DOCKER_LOG.env"
"""
# Stripe's tool: it tells the secret and then stays listening.
FAKE_STRIPE = """#!/bin/sh
echo "$*" >> "$DOCKER_LOG.stripe"
case "$*" in *--print-secret*) echo "whsec_invented"; exit ;; esac
exec sleep 20
"""
FAKE_PS = "#!/bin/sh\necho 'stripe listen'\n"


def only_this_folder(folder, **more):
    """All the script can reach: this folder and the system's own tools. Without `CARNI_ENV` it
    would read the real `.env`, and with the PATH of the machine it would call the real Stripe.
    """
    return {
        "PATH": f"{folder}:/usr/bin:/bin",
        "DOCKER_LOG": str(Path(folder) / "log"),
        "CARNI_ENV": str(Path(folder) / ".env"),
        "TMPDIR": str(folder),
        **more,
    }


class CarniScriptTests(SimpleTestCase):
    def run_with_keys(self, *steps, keys, tools=("docker", "stripe", "ps")):
        """Run the script once per step with this `.env`; return the outputs and what it asked."""
        fakes = {"docker": FAKE_DOCKER, "stripe": FAKE_STRIPE, "ps": FAKE_PS}
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            for name in tools:
                (home / name).write_text(fakes[name])
                (home / name).chmod(0o755)
            (home / ".env").write_text(keys)
            asked = home / "log.stripe"
            note = home / "carni-stripe-8000.pid"
            said = ""
            for step in steps:
                result = subprocess.run(
                    ["sh", str(SCRIPT), step],
                    env=only_this_folder(folder),
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                said += result.stdout + result.stderr
                if step == "prender" and note.exists():
                    self.wait_until_it_listens(asked)
            return {
                "said": said,
                "docker": (home / "log.env").read_text(),
                "stripe": asked.read_text() if asked.exists() else "",
                "listener": int(note.read_text()) if note.exists() else None,
            }

    def wait_until_it_listens(self, asked):
        """The fake tool starts on its own, and its file goes away with the folder."""
        for _ in range(200):
            if asked.exists() and "--forward-to" in asked.read_text():
                return
            time.sleep(0.05)
        self.fail("the fake `stripe listen` never started")

    def run_script(self, *args, **env):
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder) / "docker"
            fake.write_text(FAKE_DOCKER)
            fake.chmod(0o755)
            log = Path(folder) / "log"
            result = subprocess.run(
                ["sh", str(SCRIPT), *args],
                cwd=folder,
                env=only_this_folder(folder, **env),
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            calls = log.read_text().splitlines() if log.exists() else []
        return result, [line.split("|") for line in calls]

    def commands(self, calls):
        return [command for _project, _folder, command in calls]

    def test_prender_starts_the_store_the_mailbox_and_the_login(self):
        result, calls = self.run_script("prender")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.commands(calls)[0], "compose up -d --build --wait tienda correo login"
        )
        self.assertEqual({folder for _project, folder, _command in calls}, {str(SCRIPT.parents[2])})
        self.assertIn("/acceso/", result.stdout)
        self.assertIn("simulado", result.stdout)  # no key within reach, so no real Stripe

    def test_apagar_only_stops_so_nothing_is_lost(self):
        result, calls = self.run_script("apagar")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.commands(calls), ["compose stop"])

    def test_estado_lists_every_container(self):
        result, calls = self.run_script("estado")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.commands(calls), ["compose ps -a"])

    def test_another_word_explains_itself_and_touches_nothing(self):
        for args in ((), ("borrar",)):
            result, calls = self.run_script(*args)
            self.assertEqual(result.returncode, 2)
            self.assertIn("prender|apagar|estado", result.stderr)
            self.assertEqual(calls, [])

    def test_a_test_key_of_the_one_env_file_opens_the_payment_of_stripe_and_is_never_printed(self):
        keys = 'OTHER=1\nsk_a-line-without-a-name\nSTRIPE_SECRET_KEY="sk_test_invented"\n'

        run = self.run_with_keys("prender", "apagar", keys=keys)

        self.assertIn("own_env=1", run["docker"])  # Compose does not read that file by itself
        self.assertIn("--print-secret", run["stripe"])
        self.assertIn("http://127.0.0.1:8000/pagos/stripe/webhook/", run["stripe"])
        self.assertIn("Stripe en modo de prueba", run["said"])
        for value in ("invented", "a-line-without-a-name"):
            self.assertNotIn(value, run["said"])
        # `apagar` also ends the process that was listening.
        with self.assertRaises(ProcessLookupError):
            for _ in range(20):
                os.kill(run["listener"], 0)
                time.sleep(0.1)

    def test_the_store_receives_the_key_and_the_secret_by_their_names(self):
        run = self.run_with_keys("prender", keys="STRIPE_SECRET_KEY=sk_test_invented\n")
        os.kill(run["listener"], signal.SIGTERM)

        self.assertIn("stripe=sk_test_invented secret=whsec_invented", run["docker"])

    def test_without_a_test_key_or_its_tool_the_payment_is_simulated(self):
        for keys, tools in (
            ("", ("docker", "stripe", "ps")),
            ("STRIPE_SECRET_KEY=sk_live_invented\n", ("docker", "stripe", "ps")),
            ("STRIPE_SECRET_KEY=sk_test_invented\n", ("docker", "ps")),
        ):
            with self.subTest(keys=keys[:26], tools=tools):
                run = self.run_with_keys("prender", keys=keys, tools=tools)

                self.assertIn("stripe= secret= ", run["docker"])
                self.assertEqual((run["stripe"], run["listener"]), ("", None))
                self.assertIn("simulado", run["said"])

    def test_the_names_of_twilio_reach_the_sign_in_service(self):
        lines = ("CARNI_SMS=twilio", "TWILIO_AUTH_TOKEN=invented", "")
        run = self.run_with_keys("prender", keys="\n".join(lines))

        self.assertIn("sms=twilio twilio=invented", run["docker"])
        self.assertNotIn("invented", run["said"])

    def test_carni_proyecto_names_the_docker_project(self):
        _result, calls = self.run_script("estado", CARNI_PROYECTO="carni-acceso")
        self.assertEqual(calls[0][0], "carni-acceso")

    def test_without_a_name_compose_keeps_the_folder_name_and_its_data(self):
        _result, calls = self.run_script("estado")
        self.assertEqual(calls[0][0], "none")
