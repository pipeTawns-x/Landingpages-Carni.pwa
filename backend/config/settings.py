"""
Django settings for config project.

For more information on this file, see
https://docs.djangoproject.com/en/5.2/topics/settings/

For the full list of settings and their values, see
https://docs.djangoproject.com/en/5.2/ref/settings/
"""

import os
import re
from pathlib import Path

import django
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

from .env import (
    parse_bool,
    parse_http_url,
    parse_optional_origins,
    parse_origin,
    parse_origins,
    parse_own_machine_url,
    parse_positive_int,
    parse_samesite,
)
from .lectores import AI_READERS_PATTERN

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from backend/.env (private, not committed to git).
load_dotenv(BASE_DIR / ".env")


def require_env(name: str) -> str:
    """Return a required environment variable or fail with a clear message."""
    value = os.environ.get(name)
    if not value:
        raise ImproperlyConfigured(
            f"{name} is not set. Add it to backend/.env (see the comments in that file)."
        )
    return value


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = require_env("DJANGO_SECRET_KEY")

# Card payments (docs/contratos/pagos-y-entrega.md). Optional on purpose: without them the
# payment views answer 503 and log the missing variable name; they never use a default.
STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "").strip()
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "").strip()

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get("DJANGO_DEBUG", "False").strip().lower() in {"1", "true", "yes"}

ALLOWED_HOSTS = [
    host.strip() for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if host.strip()
]


# Application definition

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "inventory.apps.InventoryConfig",
    "panel.apps.PanelConfig",
    # The store sales: public catalogue and the sale at the counter (EBAC M16 on the real store).
    "ventas.apps.VentasConfig",
    # The records Django keeps of a sale at the counter: the ticket (cart), its link to the real
    # order (order_manager) and the catalogue as a proxy (product). The billing data (address,
    # billing_profile) waits for the decision on the CFDI.
    "address.apps.AddressConfig",
    "billing_profile.apps.BillingProfileConfig",
    "product.apps.ProductConfig",
    "cart.apps.CartConfig",
    "order_manager.apps.OrderManagerConfig",
    # The customers the staff signs up at the counter.
    "clientes.apps.ClientesConfig",
    # The one window of the store (/api/v1/), who works here, and the assistant of the customers.
    "cuentas.apps.CuentasConfig",
    "api.apps.ApiConfig",
    "asistente.apps.AsistenteConfig",
]

# Closed by default: each view opens what it needs. JSON only, because the browsable pages of the
# library would be one more screen to protect.
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "EXCEPTION_HANDLER": "api.errores.contestar",
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}

MIDDLEWARE = [
    # CSP, Permissions-Policy and Cross-Origin-Resource-Policy (config/middleware.py). First, so
    # it wraps everything: the static files WhiteNoise answers and the 413 of the size limit too.
    "config.middleware.SecurityHeadersMiddleware",
    "django.middleware.security.SecurityMiddleware",
    # Serves the files that `collectstatic` collects from the Django process itself, so a deployment
    # needs no web server for them. It goes right after SecurityMiddleware.
    # https://whitenoise.readthedocs.io/en/stable/django.html
    "whitenoise.middleware.WhiteNoiseMiddleware",
    # Refuses an oversized body from its Content-Length, before the session, CSRF or a form reads
    # it (MAX_REQUEST_BODY_BYTES below).
    "config.middleware.RequestBodyLimitMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# Answered with 403 by CommonMiddleware. robots.txt comes out before it (WhiteNoise), so whoever
# asks for the rules can read them.
DISALLOWED_USER_AGENTS = [AI_READERS_PATTERN]
# Pages of products one address can open in a minute (ventas/views/productos.py): far more than
# people open, less than a program that copies the store.
STORE_PAGES_PER_MINUTE = 120

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "panel.context_processors.store_origin",
                "panel.context_processors.agenda_campana",
                "ventas.context_processors.negocio",
                "ventas.context_processors.tienda",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# Database
# https://docs.djangoproject.com/en/5.2/ref/settings/#databases
#
# Django and Supabase share the same Postgres instance but not the same schema:
# Django-owned tables live in the `django` schema (created by a later Supabase
# migration), while existing tables in `public` belong to supabase/migrations.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": require_env("POSTGRES_DB"),
        "USER": require_env("POSTGRES_USER"),
        "PASSWORD": require_env("POSTGRES_PASSWORD"),
        "HOST": require_env("POSTGRES_HOST"),
        "PORT": require_env("POSTGRES_PORT"),
        "OPTIONS": {"options": "-c search_path=django,public"},
    }
}


# Password validation
# https://docs.djangoproject.com/en/5.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/5.2/topics/i18n/

LANGUAGE_CODE = "es-mx"

TIME_ZONE = "America/Mexico_City"

USE_I18N = True

# Django's own words win over the ones an installed library translates again: without this line,
# REST framework turns "Este campo es obligatorio." into "Este campo es requerido." on every form.
LOCALE_PATHS = [Path(django.__file__).resolve().parent / "conf" / "locale"]

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.2/howto/static-files/

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# The compiled stylesheet of the panel and its fonts live in backend/static/panel/.
# backend/assets/ (the Tailwind sources) is deliberately not listed: collectstatic
# and runserver would publish it. See "Panel stylesheet" in backend/README.md.
STATICFILES_DIRS = [BASE_DIR / "static"]

# Django is the store: the store's public/ folder (product photos, the hero video, icons) is
# served at the root of the site, as Vite served it, so /img/... keeps working. WhiteNoise serves
# these files as they are; they are not collected or hashed.
WHITENOISE_ROOT = BASE_DIR.parent / "public"

# `collectstatic` writes every static file to STATIC_ROOT with a hash in its name and a gzip copy,
# and WhiteNoise serves them with a cache that never expires: the hash changes with the content.
# The manifest that maps a name to its hashed name only exists after `collectstatic` (the Render
# build runs it), so whoever runs without it uses the plain storage instead: the tests do, through
# settings_test.py. With DEBUG on, `runserver` serves the files from where they are.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}


# Where Django sends an anonymous visitor to a view that needs a login: the panel's access
# bridge, so Django never asks for a password. The bridge sends the visitor to /acceso/,
# where Supabase signs them in and the page hands the session over to the panel.
# https://docs.djangoproject.com/en/5.2/ref/settings/#login-url
LOGIN_URL = "panel:acceso"


# Panel session handoff (Supabase -> Django)
# See docs/CONTRATO_PANEL_DJANGO.md, sections 5b and 6.
#
# The store signs an admin in with Supabase Auth and posts the access token to
# /panel/sesion/. Django opens its own session only after it has checked the
# token's signature, expiry, audience and issuer, and the role in profiles.

# The Supabase project that issues the tokens. `<SUPABASE_URL>/auth/v1` is the
# issuer a token must carry.
SUPABASE_URL = parse_http_url(require_env("SUPABASE_URL"), "SUPABASE_URL").rstrip("/")

# The publishable (anon) key the browser needs to sign in at /acceso/. It is public by design: it
# only identifies the project, and what a person may read stays behind RLS. The service key never
# goes here. Not required at import (the rest of the site works without it); without it the
# sign-in page answers 503 and says it is not configured.
SUPABASE_PUBLISHABLE_KEY = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip()

# The sign-in page (ventas/views/acceso.py). The site key of Cloudflare Turnstile is public; its
# secret lives in Supabase Auth, which checks the captcha. Codes by SMS are offered only where
# Supabase can send them (SMS_CODES=true once its provider is set).
TURNSTILE_SITE_KEY = os.environ.get("TURNSTILE_SITE_KEY", "").strip()
SMS_CODES = os.environ.get("SMS_CODES", "").strip().lower() == "true"
# The keys Cloudflare publishes for tests (1x0000…, 2x0000…, 3x0000…) let everybody through, and
# each text message costs money: a published store does not start with either mistake.
_CAPTCHA_IS_A_TEST = re.match(r"[123]x0{10}", TURNSTILE_SITE_KEY) is not None
if not DEBUG and (_CAPTCHA_IS_A_TEST or (SMS_CODES and not TURNSTILE_SITE_KEY)):
    raise ImproperlyConfigured(
        "TURNSTILE_SITE_KEY has to be the real key of this site: SMS_CODES=true needs one, and a "
        "test key of Cloudflare protects nothing."
    )
# Only the example store sets these three (config/settings_preview.py): its own sign-in service,
# the mailbox where its text messages land and the secret that signs them.
CARNI_LOGIN_SERVICE = ""
CARNI_BUZON = ""
CARNI_SMS_SECRET = ""

# Webhook (Eduardo's n8n) that forwards the Agenda reminders to WhatsApp. It must be https; empty or
# anything else means not connected.
REMINDERS_WHATSAPP_WEBHOOK_URL = os.environ.get("REMINDERS_WHATSAPP_WEBHOOK_URL", "").strip()

# How the signature is checked. Supabase signs with asymmetric keys that the
# project publishes (JWKS), the local one too; an older project signs with a
# shared secret (HS256). Exactly one mode is used: the JWKS URL when it is set, otherwise the
# secret. The token never chooses the mode, so a token signed with the other
# kind of key is refused instead of being checked against the wrong one.
SUPABASE_JWKS_URL = os.environ.get("SUPABASE_JWKS_URL", "").strip()
SUPABASE_JWT_SECRET = os.environ.get("SUPABASE_JWT_SECRET", "").strip()
if SUPABASE_JWKS_URL:
    parse_http_url(SUPABASE_JWKS_URL, "SUPABASE_JWKS_URL")
elif not SUPABASE_JWT_SECRET:
    raise ImproperlyConfigured(
        "Neither SUPABASE_JWKS_URL nor SUPABASE_JWT_SECRET is set. Add one to backend/.env "
        "(see the comments in that file): the first for a project that signs with "
        "asymmetric keys, the second for the local Supabase."
    )

# Where the store lives, and which origins may post a token to the panel. They
# are separate on purpose: the second list is a security allow-list.
STORE_ORIGIN = parse_origin(require_env("STORE_ORIGIN"), "STORE_ORIGIN")
# The sign-in is a page of Django itself now (ventas:acceso), so the handoff to the panel is
# same-origin: the page posts the token to /panel/sesion/ from the same site. The path is written
# out because settings cannot reverse a URL; ventas/tests/test_acceso.py pins it to
# reverse("ventas:acceso"). PANEL_ALLOWED_ORIGINS must list the site's own origin.
STORE_LOGIN_URL = "/acceso/"
PANEL_ALLOWED_ORIGINS = parse_origins(require_env("PANEL_ALLOWED_ORIGINS"), "PANEL_ALLOWED_ORIGINS")

# The oldest a token may be (counted from its `iat`) when it is handed over.
PANEL_TOKEN_MAX_AGE_SECONDS = parse_positive_int(
    require_env("PANEL_TOKEN_MAX_AGE_SECONDS"), "PANEL_TOKEN_MAX_AGE_SECONDS"
)

# The language model of the store. Only a service on this same machine is accepted, never a third
# party: a model reads what customers write. Empty means there is no model.
ASSISTANT_MODEL_URL = parse_own_machine_url(
    os.environ.get("ASSISTANT_MODEL_URL"), "ASSISTANT_MODEL_URL"
)
ASSISTANT_MODEL_NAME = os.environ.get("ASSISTANT_MODEL_NAME", "").strip() or "qwen3.5:4b"

# Review invite links: a reviewer opens the panel from a link instead of signing in at the
# store (see "Enlaces de invitado para revisión" in backend/README.md). A link is a way into
# the panel, so the feature is off unless the environment turns it on, and it belongs on a
# deployment with fake data, never on one with real data. When it is off, the invite URL is
# a 404.
REVIEW_INVITES_ENABLED = parse_bool(
    os.environ.get("REVIEW_INVITES_ENABLED"), "REVIEW_INVITES_ENABLED", default=False
)

# Session and CSRF cookies, and the Referrer-Policy header
# https://docs.djangoproject.com/en/5.2/topics/security/
#
# `Secure` keeps the cookies off plain http. It is on whenever DEBUG is off, so a
# deployment cannot forget it, and local development over http keeps working with
# DJANGO_DEBUG=True. The three flags can be set from backend/.env.
SESSION_COOKIE_SECURE = parse_bool(
    os.environ.get("DJANGO_COOKIE_SECURE"), "DJANGO_COOKIE_SECURE", default=not DEBUG
)
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
# The panel's pages never read the session cookie from JavaScript.
SESSION_COOKIE_HTTPONLY = parse_bool(
    os.environ.get("DJANGO_COOKIE_HTTPONLY"), "DJANGO_COOKIE_HTTPONLY", default=True
)
# Lax, never Strict: see parse_samesite for why the handoff cannot work with Strict.
SESSION_COOKIE_SAMESITE = parse_samesite(
    os.environ.get("DJANGO_COOKIE_SAMESITE"),
    "DJANGO_COOKIE_SAMESITE",
    secure=SESSION_COOKIE_SECURE,
)
CSRF_COOKIE_SAMESITE = SESSION_COOKIE_SAMESITE
# A panel session lasts a working day, not Django's two weeks. It does not slide,
# so it ends eight hours after the handoff and the admin hands over again.
SESSION_COOKIE_AGE = 8 * 60 * 60

# Nothing the panel links to learns where the visitor came from. It is
# `same-origin` and not `no-referrer` on purpose: with `no-referrer` browsers send
# `Origin: null` on every POST, even to the same site, and Django's CSRF check
# refuses `null`, which would break the logout, the product forms and the admin.
SECURE_REFERRER_POLICY = "same-origin"


# Behind a proxy that ends TLS
# https://docs.djangoproject.com/en/5.2/ref/settings/#secure-proxy-ssl-header
#
# A platform such as Render ends TLS at its edge and talks plain http to this process, with
# `X-Forwarded-Proto: https` set. Without the line below Django sees every request as http:
# `request.is_secure()` is false and the CSRF check, which compares the `Origin` of a form (https)
# with the scheme of the request, refuses every POST. It is off unless asked for, because Django
# believes that header: it has to be one that a proxy sets and a client cannot, and with the app
# reachable some other way anyone could send it.
BEHIND_PROXY = parse_bool(
    os.environ.get("DJANGO_BEHIND_PROXY"), "DJANGO_BEHIND_PROXY", default=False
)
if BEHIND_PROXY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# HTTPS only, once the cookies are secure (the deployment): every http request is redirected to
# https and browsers are told, for a year, to never try http again (HSTS, subdomains included;
# no preload, which is a commitment to the browsers' lists). A local http run, with the cookies
# not secure, keeps both off. Behind a TLS proxy Django sees https only through the header above,
# so without DJANGO_BEHIND_PROXY every request would look like http and the redirect would loop:
# the redirect is on by default only behind the proxy, and asking for it without the proxy fails
# the start. DJANGO_SSL_REDIRECT=false leaves it to a platform that redirects at its edge.
SECURE_HSTS_SECONDS = 31536000 if SESSION_COOKIE_SECURE else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = SESSION_COOKIE_SECURE
SECURE_SSL_REDIRECT = parse_bool(
    os.environ.get("DJANGO_SSL_REDIRECT"),
    "DJANGO_SSL_REDIRECT",
    default=SESSION_COOKIE_SECURE and BEHIND_PROXY,
)
if SECURE_SSL_REDIRECT and not BEHIND_PROXY:
    raise ImproperlyConfigured(
        "DJANGO_SSL_REDIRECT needs DJANGO_BEHIND_PROXY=true: behind a TLS proxy every request "
        "looks like http to Django and the redirect would never end."
    )

# Largest request body accepted, in bytes (default 6 MiB: a 5 MB product photo plus its form).
MAX_REQUEST_BODY_BYTES = parse_positive_int(
    os.environ.get("MAX_REQUEST_BODY_BYTES", str(6 * 1024 * 1024)), "MAX_REQUEST_BODY_BYTES"
)

# Anonymous checkout throttle (POST /carrito/pedido/)
#
# At most CHECKOUT_THROTTLE_LIMIT order attempts per client IP and per session inside
# CHECKOUT_THROTTLE_WINDOW_SECONDS, counted in Django's cache. The default cache is per
# process, which is exact because render.yaml starts one gunicorn worker; more workers need a
# shared CACHES backend.
# Behind a proxy the client IP is the last X-Forwarded-For entry, the one the proxy itself added;
# the earlier ones are written by the client and are never read. Without a proxy it is REMOTE_ADDR.
CHECKOUT_THROTTLE_LIMIT = parse_positive_int(
    os.environ.get("CHECKOUT_THROTTLE_LIMIT", "5"), "CHECKOUT_THROTTLE_LIMIT"
)
CHECKOUT_THROTTLE_WINDOW_SECONDS = parse_positive_int(
    os.environ.get("CHECKOUT_THROTTLE_WINDOW_SECONDS", "3600"), "CHECKOUT_THROTTLE_WINDOW_SECONDS"
)
CHECKOUT_TRUST_FORWARDED_FOR = BEHIND_PROXY

# The counters above and the cart-write limit live in this cache. The built-in default keeps only
# 300 entries and drops the oldest first, so a flood of requests from other addresses would push a
# client's counter out and hand them a fresh window; 10,000 entries (a few MB) makes that flood
# impractical. Still per process: exact for the one gunicorn worker of render.yaml.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "carni-throttle",
        "OPTIONS": {"MAX_ENTRIES": 10000},
    }
}

# Other origins that may post a form here, comma-separated (optional). The host the request came to
# is always trusted, so this is only for a second domain.
CSRF_TRUSTED_ORIGINS = parse_optional_origins(
    os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS"), "DJANGO_CSRF_TRUSTED_ORIGINS"
)

# The panel logs why it refused a handoff (never the token) so the reason can
# be found on the server while the browser only gets a generic refusal.
#
# The console handler also redacts the token of a review invite link, which sits in the path:
# a 500 on /panel/invitado/<token>/ is logged by `django.request` with that path.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "%(levelname)s %(name)s: %(message)s"},
    },
    "filters": {
        "redact_invite_token": {"()": "config.logging_filters.RedactInviteToken"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "plain",
            "filters": ["redact_invite_token"],
        },
    },
    "loggers": {
        "panel": {"handlers": ["console"], "level": "INFO"},
        # A server error and its traceback. Django writes them to the console only with DEBUG on
        # and mails them to ADMINS otherwise, so on a host that shows the output of the process
        # (Render) they would vanish. Only errors: a 404 is logged as a warning with its path, and
        # the path of a review invite holds its token (the filter above covers the errors that do
        # get through). `propagate` is off so that, with DEBUG on, Django's own console handler
        # does not repeat them.
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
    },
}

# Default primary key field type
# https://docs.djangoproject.com/en/5.2/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
