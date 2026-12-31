"""The pass of our own reader (`asistente.lector`): it goes over the limit of pages per minute.

It is signed with the key of the store and lasts a quarter of an hour, so nobody else can make one.
"""

from django.core import signing

HEADER = "X-Carni-Lector"
SECONDS = 15 * 60


def _signer():
    return signing.TimestampSigner(salt="carni.lector")


def pase() -> str:
    return _signer().sign("lector")


def con_pase(request) -> bool:
    try:
        _signer().unsign(request.headers.get(HEADER, ""), max_age=SECONDS)
    except signing.BadSignature:
        return False
    return True
