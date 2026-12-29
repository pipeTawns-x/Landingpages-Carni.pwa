"""The language model on this machine (Ollama): it only writes the words.

Its address is `settings.ASSISTANT_MODEL_URL`, always a service on this same machine. It keeps no
memory of its own: each question carries everything it may know. One question at a time: who
arrives while it is busy waits a few seconds for the turn, and only a few wait at once. Any
trouble (no address, off, slow, busy, a strange answer) is `SinModelo`, so the rules answer.

Ollama also lists models that run on its servers (their name ends in "cloud"): those are never
asked. The request asks for no reasoning, and `thinking` is never read. A model that cannot stop
reasoning writes it into the answer; `asistente.revision` throws that answer away.
"""

import contextlib
import http.client
import json
import secrets
import time
import urllib.request

from django.conf import settings
from django.core.cache import cache

# Under the 30 seconds gunicorn gives a request.
TIMEOUT_SECONDS = 25
ANSWER_MAX_BYTES = 200_000
WAIT_SECONDS = 4
WAITING_MOST = 2
_PAUSE_SECONDS = 0.2
_TURN_KEY = "asistente:modelo-ocupado"
_WAITING_KEY = "asistente:modelo-esperan"


class SinModelo(Exception):
    """The model did not answer; `ocupado` says it was taken by another question."""

    def __init__(self, ocupado=False):
        super().__init__("busy" if ocupado else "unavailable")
        self.ocupado = ocupado


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _take(mine):
    return cache.add(_TURN_KEY, mine, TIMEOUT_SECONDS + 5)


def _wait(mine):
    """Wait for the turn to be free; False when too many wait already or it takes too long."""
    try:
        # One value to count from; it goes away on its own a minute after the first who waited.
        waiting = 1 if cache.add(_WAITING_KEY, 1, 60) else cache.incr(_WAITING_KEY)
    except ValueError:  # it expired in between
        waiting = 1
    try:
        if waiting > WAITING_MOST:
            return False
        until = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < until:
            time.sleep(_PAUSE_SECONDS)
            if _take(mine):
                return True
        return False
    finally:
        with contextlib.suppress(ValueError):  # the counter expired meanwhile
            cache.decr(_WAITING_KEY)


@contextlib.contextmanager
def turn():
    """The one place for a question to the model; raises `SinModelo` when it stays taken.

    Gives the seconds spent waiting, which come out of the time the model has to answer.
    """
    mine = secrets.token_hex(8)
    start = time.monotonic()
    if not _take(mine) and not _wait(mine):
        raise SinModelo(ocupado=True)
    try:
        yield time.monotonic() - start
    finally:
        # Only our own turn is given back: a slow question may have lost it to another one.
        if cache.get(_TURN_KEY) == mine:
            cache.delete(_TURN_KEY)


def pedir(messages):
    """Send `messages` and return the text of the answer."""
    if not settings.ASSISTANT_MODEL_URL or settings.ASSISTANT_MODEL_NAME.endswith("cloud"):
        raise SinModelo
    body = {
        "model": settings.ASSISTANT_MODEL_NAME,
        "messages": messages,
        "stream": False,
        "think": False,
        "keep_alive": "2m",
        "options": {"temperature": 0.4, "num_predict": 400, "num_ctx": 4096},
    }
    request = urllib.request.Request(
        f"{settings.ASSISTANT_MODEL_URL}/api/chat",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    # No proxy and no redirect: what a customer wrote stays on this machine.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    with turn() as waited:
        # Waiting and answering together stay under the time of the request.
        timeout = TIMEOUT_SECONDS - min(waited, TIMEOUT_SECONDS / 2)
        try:
            with opener.open(request, timeout=timeout) as response:
                data = json.loads(response.read(ANSWER_MAX_BYTES))
            text = data["message"]["content"]
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
            raise SinModelo from None
    if not isinstance(text, str) or not text.strip():
        raise SinModelo
    return text
