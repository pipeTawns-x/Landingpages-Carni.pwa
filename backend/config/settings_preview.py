"""Settings for the local preview: real pages, real catalogue, synthetic orders, this machine only.

They build on config.settings_test, which already replaces every Supabase value with a fake one
before the regular settings are imported, and add what a browser needs: DEBUG, the loopback hosts,
a SQLite file that survives between runs, and the routes of config.urls_preview. Nothing here
reaches Supabase, Render or backend/.env.

They refuse to load on Render (which sets RENDER in the environment of every service) and with a
database file that is not an absolute path outside the repository.
"""

import importlib
import ipaddress
import os
import secrets
import tempfile
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

REPO_ROOT = Path(__file__).resolve().parents[2]

if "RENDER" in os.environ:
    raise ImproperlyConfigured(
        "The preview settings refuse to load where RENDER is set: they are for this machine only."
    )


def preview_database_path(raw: str) -> Path:
    """Return the SQLite file of the preview, refusing one that is not a file outside the repo."""
    path = Path(raw)
    if raw == ":memory:" or not path.is_absolute():
        raise ImproperlyConfigured(f"CARNI_PREVIEW_DB must be an absolute file path, not {raw!r}.")
    if path.resolve().is_relative_to(REPO_ROOT.resolve()):
        raise ImproperlyConfigured(
            f"CARNI_PREVIEW_DB must be outside the repository ({REPO_ROOT}), not {raw!r}."
        )
    return path


PREVIEW_DB = preview_database_path(
    os.environ.get("CARNI_PREVIEW_DB")
    or str(Path(tempfile.gettempdir()) / "carni-preview" / "preview.sqlite3")
)


def private_directory(directory: Path) -> None:
    """Create the database directory for this user only (0o700), refusing anyone else's."""
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = directory.stat()
    if info.st_uid != os.getuid():
        raise ImproperlyConfigured(
            f"The preview database directory {directory} is owned by another user."
        )
    if info.st_mode & 0o077:
        raise ImproperlyConfigured(
            f"The preview database directory {directory} must be 0o700, "
            f"not {oct(info.st_mode & 0o777)}."
        )


private_directory(PREVIEW_DB.parent)

# backend/.env is never read: python-dotenv skips load_dotenv() while this is set.
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
# The regular settings require these. None of them reaches a real service: the database is the
# SQLite file above, and config.settings_test overwrites every Supabase value.
# The secret is random on every start and never comes from the shell, so a reload of runserver
# ends the sessions it signed: open the invite link again.
os.environ["DJANGO_SECRET_KEY"] = secrets.token_urlsafe(48)
for name in ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_HOST"):
    os.environ[name] = "preview-unused"
os.environ["POSTGRES_PASSWORD"] = secrets.token_urlsafe(16)
os.environ["POSTGRES_PORT"] = "5432"
os.environ["DJANGO_DEBUG"] = "True"
os.environ["DJANGO_ALLOWED_HOSTS"] = ""

from .settings_test import *  # noqa: E402, F403

# Already loaded by config.settings_test, after it set the fake values the regular settings read.
base = importlib.import_module("config.settings")

CARNI_PREVIEW = True
DEBUG = True
# Where Ajustes, Equipo finds an account by its phone here (cuentas/equipo.py).
ACCOUNT_BY_PHONE = "cuentas.ejemplo.por_telefono"
# ".localhost" always means this computer: clienta.localhost, carnicero.localhost and
# duena.localhost keep their own cookies, so several people can be signed in side by side.
ALLOWED_HOSTS = ["127.0.0.1", "localhost", ".localhost"]
ROOT_URLCONF = "config.urls_preview"
# The barrier is runserver bound to 127.0.0.1 plus this middleware, which answers 404 to any
# request that does not come from loopback; ALLOWED_HOSTS only checks a header the client writes.
MIDDLEWARE = ["config.urls_preview.LoopbackOnlyMiddleware", *MIDDLEWARE]  # noqa: F405
# settings_test drops WhiteNoise, so the preview puts it back to serve public/ (WHITENOISE_ROOT):
# without it every /img/ asset answers 404 and the screenshots show broken images.
MIDDLEWARE.insert(
    MIDDLEWARE.index("django.middleware.security.SecurityMiddleware") + 1,
    "whitenoise.middleware.WhiteNoiseMiddleware",
)

# The store is the preview itself, so the CSP names no other origin.
# scripts/preview.sh passes its port in CARNI_PREVIEW_PORT; the origin must match it or the CSP
# blocks the panel's own images.
_preview_port = os.environ.get("CARNI_PREVIEW_PORT", "8000")
if not _preview_port.isdigit():
    raise ImproperlyConfigured("CARNI_PREVIEW_PORT must be a port number.")

DOCKER_NETWORKS = [
    ipaddress.ip_network(network) for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
]


def docker_gateway(raw: str) -> str:
    """Return the address of the gateway of a Docker network, or "" when there is none."""
    try:
        if not raw or any(ipaddress.ip_address(raw) in network for network in DOCKER_NETWORKS):
            return raw
    except ValueError:
        pass
    raise ImproperlyConfigured(
        f"CARNI_PREVIEW_GATEWAY must be the private address of a Docker network, not {raw!r}."
    )


# Only .devcontainer/tienda.sh sets it. In the container, what this computer asks for arrives from
# the gateway of the Docker network, because the port is published on 127.0.0.1 and nowhere else.
PREVIEW_GATEWAY = docker_gateway(os.environ.get("CARNI_PREVIEW_GATEWAY", ""))
STORE_ORIGIN = f"http://127.0.0.1:{_preview_port}"
# The local model of this computer, if Ollama is open; the container sees it by another name.
_model_port = os.environ.get("CARNI_PREVIEW_MODEL_PORT", "11434")
if not _model_port.isdigit():
    raise ImproperlyConfigured("CARNI_PREVIEW_MODEL_PORT must be a port number.")
_model_host = "host.docker.internal" if PREVIEW_GATEWAY else "127.0.0.1"
ASSISTANT_MODEL_URL = f"http://{_model_host}:{_model_port}"
PANEL_ALLOWED_ORIGINS = [STORE_ORIGIN, f"http://localhost:{_preview_port}"]

# The preview is opened with a review invite (scripts/preview.sh prints it).
REVIEW_INVITES_ENABLED = True
# Cookies of their own, so the preview does not overwrite those of another Django on 127.0.0.1.
SESSION_COOKIE_NAME = "carni_preview_sessionid"
CSRF_COOKIE_NAME = "carni_preview_csrftoken"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": PREVIEW_DB,
    }
}

# The test settings silence the log; the preview shows it in the terminal again.
LOGGING = base.LOGGING

# The preview's card payment, with no network: config.urls_preview installs the fake provider.
# The webhook secret is new on every start, 0600, next to the preview database, never printed;
# the e2e reads that file to sign checkout.session.completed.
from ventas.payments.preview_secret import preview_webhook_secret  # noqa: E402

STRIPE_SECRET_KEY = f"preview-{secrets.token_hex(8)}"
STRIPE_WEBHOOK_SECRET = preview_webhook_secret(PREVIEW_DB.parent / "webhook-secret")

# With a test key of Stripe the payment goes through Stripe's own page, in test mode: no money
# moves. scripts/carni.sh hands over the key and the webhook secret of `stripe listen`. A live key
# stops the start, and so does a key alone: a payment would be taken and no order would be born.
CARNI_STRIPE_TEST = bool(os.environ.get("CARNI_STRIPE_KEY", "").strip())
if CARNI_STRIPE_TEST:
    STRIPE_SECRET_KEY = os.environ["CARNI_STRIPE_KEY"].strip()
    STRIPE_WEBHOOK_SECRET = os.environ.get("CARNI_STRIPE_WEBHOOK_SECRET", "").strip()
    if not STRIPE_SECRET_KEY.startswith(("sk_test_", "rk_test_")):
        raise ImproperlyConfigured("CARNI_STRIPE_KEY must be a test key of Stripe.")
    if not STRIPE_WEBHOOK_SECRET.startswith("whsec_"):
        raise ImproperlyConfigured("CARNI_STRIPE_WEBHOOK_SECRET is missing: see scripts/carni.sh.")

# The sample accounts sign their own keys (`manage.py llave_de_ejemplo`). The secret is kept next
# to the sample database, so the server and the command agree.
SUPABASE_JWKS_URL = ""
SUPABASE_JWT_SECRET = preview_webhook_secret(PREVIEW_DB.parent / "key-secret")
# `/acceso/` offers those accounts here and in no other place.
base.TEMPLATES[0]["OPTIONS"]["context_processors"].append("cuentas.ejemplo.cuentas_de_ejemplo")

# The sign-in service of this computer (.devcontainer/docker-compose.yml): accounts with a password
# and with codes by mail and SMS. Without it (scripts/preview.sh, the tests) only the sample
# buttons open a session. Its keys are invented on this computer and read from their volume.
CARNI_LOGIN_SERVICE = os.environ.get("CARNI_LOGIN_SERVICE", "")
_keys = Path(os.environ.get("CARNI_LLAVES") or "/nonexistent")
if CARNI_LOGIN_SERVICE and (_keys / "jwt").is_file():
    SUPABASE_JWT_SECRET = (_keys / "jwt").read_text().strip()
    CARNI_SMS_SECRET = (_keys / "sms").read_text().strip()
    # The browser reaches Supabase Auth through the store itself (config/login_de_ejemplo.py).
    SUPABASE_URL = STORE_ORIGIN
    # Supabase Auth asks for the mails and hands the SMS over by this name.
    ALLOWED_HOSTS = [*ALLOWED_HOSTS, "host.docker.internal"]
    # The test site key Cloudflare publishes; the service holds the matching test secret.
    TURNSTILE_SITE_KEY = "1x00000000000000000000AA"
    SMS_CODES = True
    _mailbox_port = os.environ.get("CARNI_BUZON_PUERTO", "8025")
    if not _mailbox_port.isdigit():
        raise ImproperlyConfigured("CARNI_BUZON_PUERTO must be a port number.")
    # With Twilio the text messages go to the phone, not to the mailbox.
    CARNI_BUZON = (
        "" if os.environ.get("CARNI_SMS") == "twilio" else f"http://127.0.0.1:{_mailbox_port}"
    )
    EMAIL_HOST, EMAIL_PORT = "correo", 1025
else:
    CARNI_LOGIN_SERVICE = ""
