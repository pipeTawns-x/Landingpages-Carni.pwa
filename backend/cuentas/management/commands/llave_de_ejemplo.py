"""`manage.py llave_de_ejemplo ana`: a key of one hour for Postman, only in the example store."""

import time

import jwt
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from cuentas.ejemplo import CUENTAS
from panel.supabase_auth import AUDIENCE, expected_issuer

LIFETIME_SECONDS = 3600


class Command(BaseCommand):
    help = "Imprime una llave Bearer de una cuenta de ejemplo (solo en la tienda de ejemplo)."

    def add_arguments(self, parser):
        parser.add_argument("cuenta", choices=sorted(CUENTAS))

    def handle(self, *args, **options):
        if not getattr(settings, "CARNI_PREVIEW", False):
            raise CommandError(
                "Las llaves de ejemplo solo existen en la tienda de ejemplo "
                "(config.settings_preview)."
            )
        cuenta = CUENTAS[options["cuenta"]]
        now = int(time.time())
        claims = {
            "sub": str(cuenta.account_id),
            "email": cuenta.email,
            "role": "authenticated",
            "aud": AUDIENCE,
            "iss": expected_issuer(),
            "iat": now,
            "exp": now + LIFETIME_SECONDS,
        }
        self.stdout.write(jwt.encode(claims, settings.SUPABASE_JWT_SECRET, algorithm="HS256"))
