"""Settings for `manage.py test`.

The real settings point at the shared local Supabase Postgres, and the tests
must not touch it. Django cannot build a test database there (the `django`
role is NOCREATEDB), and the catalog tables are unmanaged mirrors of tables
that Supabase owns. So `manage.py test` selects these settings, which run the
tests on an in-memory SQLite database that Django creates and throws away on
its own.
"""

import os
import secrets

# The panel's configuration is required by the regular settings, which read it
# from the environment while they are imported. The tests set the values below
# first, so these never come from backend/.env or from the shell they run from.
# The signing secret is random on every run: nothing here can be mistaken for a
# real one, and no test can rely on a value it did not read from the settings.
os.environ["SUPABASE_URL"] = "http://supabase.test"
os.environ["SUPABASE_JWKS_URL"] = ""
os.environ["SUPABASE_JWT_SECRET"] = secrets.token_urlsafe(48)
os.environ["SUPABASE_PUBLISHABLE_KEY"] = "sb_publishable_only_for_tests"
os.environ["STORE_ORIGIN"] = "http://store.test"
os.environ["PANEL_ALLOWED_ORIGINS"] = "http://store.test"
os.environ["PANEL_TOKEN_MAX_AGE_SECONDS"] = "300"
# The cookie flags too: the test client speaks plain http, and the expected
# values must not depend on whether DJANGO_DEBUG is on in backend/.env.
os.environ["DJANGO_COOKIE_SECURE"] = "False"
os.environ["DJANGO_COOKIE_HTTPONLY"] = "True"
os.environ["DJANGO_COOKIE_SAMESITE"] = "Lax"
# The review invites stay off unless a test turns them on. An empty value is the "unset" case, so
# the tests see the default whatever backend/.env says.
os.environ["REVIEW_INVITES_ENABLED"] = ""
# No test talks to a real model.
os.environ["ASSISTANT_MODEL_URL"] = ""
# The deployment settings start unset, for the same reason.
os.environ["DJANGO_BEHIND_PROXY"] = ""
os.environ["DJANGO_CSRF_TRUSTED_ORIGINS"] = ""
# The regular settings also require the signing key and the Postgres
# connection. Without them, `manage.py test` stops before the first test on a
# machine with no backend/.env, such as the CI runner. The key is random on
# every run, like the JWT secret above. The connection values are only
# placeholders: DATABASES is replaced with SQLite below, so nothing connects.
os.environ["DJANGO_SECRET_KEY"] = secrets.token_urlsafe(50)
os.environ["POSTGRES_DB"] = "unused_in_tests"
os.environ["POSTGRES_USER"] = "unused_in_tests"
os.environ["POSTGRES_PASSWORD"] = "unused_in_tests"
os.environ["POSTGRES_HOST"] = "localhost"
os.environ["POSTGRES_PORT"] = "5432"

from .settings import *  # noqa: E402, F403

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

# Build the inventory and panel tables straight from the models instead of
# running their migrations: the mirrored tables are unmanaged, so the
# migrations never create them, and the tests need them to exist.
MIGRATION_MODULES = {"inventory": None, "panel": None, "ventas": None}

TEST_RUNNER = "config.test_runner.UnmanagedModelsTestRunner"

# The real settings serve static files with WhiteNoise, under hashed names that need `collectstatic`
# to have run (the Render build does it). The tests serve them from where they are, as before, and
# leave WhiteNoise out: it warns about a STATIC_ROOT that does not exist yet.
STORAGES = {
    **STORAGES,  # noqa: F405
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
MIDDLEWARE = [
    middleware
    for middleware in MIDDLEWARE  # noqa: F405
    if middleware != "whitenoise.middleware.WhiteNoiseMiddleware"
]

# MD5 is insecure and fast, which is what a throwaway test database wants.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Tests that look at the log do it with assertLogs; everything else stays quiet.
LOGGING = {**LOGGING, "handlers": {"console": {"class": "logging.NullHandler"}}}  # noqa: F405

# Every test asks from the same address; the ones of the limit set their own.
STORE_PAGES_PER_MINUTE = 100_000
