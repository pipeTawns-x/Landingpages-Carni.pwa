"""Test runner that creates the tables of unmanaged models.

Django's docs say: "For tests involving models with managed=False, it's up to
you to ensure the correct tables are created as part of the test setup."
(https://docs.djangoproject.com/en/5.2/ref/models/options/#managed)

`inventory.Category` and `inventory.Product` are unmanaged mirrors of tables
that Supabase owns, so the test database would never get them. This runner
flips `managed` to True before the test database is built and puts the flag
back afterwards. It only changes model options in memory, for the length of the
run.

It also removes stale clones of the test database. On macOS `--parallel` starts
its workers with `spawn`, and Django 5.2 copies the in-memory database to
`<alias>_<n>.sqlite3` in the current directory for each worker. A run that is
cut short leaves them behind; they are removed before and after every run.
"""

import re
from pathlib import Path

from django.apps import apps
from django.db import connections
from django.test.runner import DiscoverRunner


def remove_stale_clones(directory, aliases):
    """Delete `<alias>_<n>.sqlite3` files of the given aliases in `directory`; return them."""
    pattern = re.compile(rf"(?:{'|'.join(re.escape(alias) for alias in aliases)})_[0-9]+\.sqlite3")
    removed = [
        path
        for path in Path(directory).iterdir()
        if path.is_file() and pattern.fullmatch(path.name)
    ]
    for path in removed:
        path.unlink()
    return removed


def _sqlite_aliases():
    return [alias for alias in connections if connections[alias].vendor == "sqlite"]


class UnmanagedModelsTestRunner(DiscoverRunner):
    """Make Django create tables for unmanaged models in the test database."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.unmanaged_models = []

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        # Runs before setup_databases(), so migrate/syncdb sees managed=True.
        self.unmanaged_models = [model for model in apps.get_models() if not model._meta.managed]
        for model in self.unmanaged_models:
            model._meta.managed = True

    def setup_databases(self, **kwargs):
        remove_stale_clones(Path.cwd(), _sqlite_aliases())
        return super().setup_databases(**kwargs)

    def teardown_databases(self, old_config, **kwargs):
        super().teardown_databases(old_config, **kwargs)
        remove_stale_clones(Path.cwd(), _sqlite_aliases())

    def teardown_test_environment(self, **kwargs):
        for model in self.unmanaged_models:
            model._meta.managed = False
        super().teardown_test_environment(**kwargs)
