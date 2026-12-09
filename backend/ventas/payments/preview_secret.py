"""The webhook secret of the local preview, written for this user only (standard library only).

`config.settings_preview` imports this module while the settings load, before Django's apps are
ready, so it imports nothing of Django or of the project.
"""

import os
import secrets
from pathlib import Path


def preview_webhook_secret(path: Path) -> str:
    """The preview's webhook secret, kept in `path` (0600, in a 0700 directory).

    A new random one is written only when the file is missing: every settings load (the server,
    and any management command under config.settings_preview) reads the same one, so a command
    never rotates the running server's secret. backend/scripts/preview.sh deletes the file before
    it starts the server, so each preview start gets a new secret. Never printed or logged.
    """
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        value = path.read_text().strip()
        if value:
            os.chmod(path, 0o600)
            return value
        path.unlink()  # an empty file is a broken start: make a new secret
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    value = secrets.token_urlsafe(32)
    with os.fdopen(descriptor, "w") as handle:
        handle.write(value)
    os.chmod(path, 0o600)
    return value
