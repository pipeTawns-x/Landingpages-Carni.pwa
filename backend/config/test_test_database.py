"""The test database never leaves files in the repository.

On macOS the runner starts `--parallel` workers with `spawn`, and Django 5.2 copies the in-memory
SQLite database to `default_<n>.sqlite3` in the current directory for each worker (the path is
fixed in `DatabaseCreation.setup_worker_connection`). Django removes them at the end of a run, but
a run that is cut short left `backend/default_{1..4}.sqlite3` behind. The runner removes stale
clones before and after every run, and git ignores them.
"""

import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from config.test_runner import remove_stale_clones

REPO_DIR = Path(__file__).resolve().parent.parent.parent


class StaleClonesTests(SimpleTestCase):
    def test_only_the_clones_of_a_parallel_run_are_removed(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            for name in (
                "default_1.sqlite3",
                "default_12.sqlite3",
                "default.sqlite3",
                "x_1.sqlite3",
                "default_a.sqlite3",
            ):
                (directory / name).write_bytes(b"")

            removed = remove_stale_clones(directory, aliases=["default"])

            self.assertEqual(
                sorted(path.name for path in removed), ["default_1.sqlite3", "default_12.sqlite3"]
            )
            self.assertEqual(
                sorted(path.name for path in directory.iterdir()),
                ["default.sqlite3", "default_a.sqlite3", "x_1.sqlite3"],
            )

    def test_git_ignores_the_clones(self):
        ignored = (REPO_DIR / ".gitignore").read_text(encoding="utf-8").splitlines()

        self.assertIn("backend/default_*.sqlite3", ignored)
