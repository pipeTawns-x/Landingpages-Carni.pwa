"""The `Authorization: Bearer` key of the API, for Postman and apps.

The key is the access token Supabase Auth gave the person. Django issues none and keeps no
password: `panel.supabase_auth` verifies the signature, the issuer and the expiry, the same way
for the panel and for here. It names an account and nothing else: it does not open the panel and
it does not write products (those views only listen to the session of the panel).
"""

from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken

from cuentas.bloqueo import SUSPENDED, esta_bloqueada
from cuentas.sesion import llave_cerrada
from panel.access import get_or_create_panel_user_by_id
from panel.supabase_auth import TokenRejected, VerifiedToken, verify_signed_token

REFUSED = "Tu llave no sirve o ya venció. Entra de nuevo."


class LlaveSupabase(JWTAuthentication):
    """Simple JWT reads the header; who signed the token is checked by the store's own door."""

    def get_validated_token(self, raw_token: bytes) -> VerifiedToken:
        try:
            return verify_signed_token(raw_token.decode("latin-1"))
        except TokenRejected:
            raise InvalidToken(REFUSED) from None

    def get_user(self, validated_token: VerifiedToken):
        if esta_bloqueada(validated_token.user_id):
            raise PermissionDenied(SUSPENDED)
        user = get_or_create_panel_user_by_id(validated_token.user_id, validated_token.email)
        if not user.is_active or llave_cerrada(validated_token):
            raise AuthenticationFailed(REFUSED)
        return user
