"""The language model on this machine (Ollama): it only writes the words.

Its address is `settings.ASSISTANT_MODEL_URL`, always a service on this same machine. It keeps no
memory of its own: each question carries everything it may know. One question at a time, and any
trouble (no address, off, slow, busy, a strange answer) is `SinModelo`, so the rules answer.

Ollama also lists models that run on its servers (their name ends in "cloud"): those are never
asked. The request asks for no reasoning, and `thinking` is never read. A model that cannot stop
reasoning writes it into the answer; `asistente.revision` throws that answer away.
"""

import contextlib
import http.client
import json
import secrets
import urllib.request

from django.conf import settings
from django.core.cache import cache

# Under the 30 seconds gunicorn gives a request.
TIMEOUT_SECONDS = 25
ANSWER_MAX_BYTES = 200_000
_TURN_KEY = "asistente:modelo-ocupado"


class SinModelo(Exception):
    """The model did not answer; `ocupado` says it was taken by another question."""

    def __init__(self, ocupado=False):
        super().__init__("busy" if ocupado else "unavailable")
        self.ocupado = ocupado


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


@contextlib.contextmanager
def turn():
    """The one place for a question to the model; raises `SinModelo` when it is taken."""
    mine = secrets.token_hex(8)
    if not cache.add(_TURN_KEY, mine, TIMEOUT_SECONDS + 5):
        raise SinModelo(ocupado=True)
    try:
        yield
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
    with turn():
        try:
            with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
                data = json.loads(response.read(ANSWER_MAX_BYTES))
            text = data["message"]["content"]
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
            raise SinModelo from None
    if not isinstance(text, str) or not text.strip():
        raise SinModelo
    return text
