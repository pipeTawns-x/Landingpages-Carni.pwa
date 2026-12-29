"""How often the public window may be read from one address."""

from rest_framework.permissions import SAFE_METHODS
from rest_framework.throttling import BaseThrottle

from panel.access import is_panel_admin
from ventas import throttle

READS_PER_MINUTE = 120
TOO_MANY = "Hiciste muchas consultas seguidas. Espera un minuto e intenta otra vez."


class LecturaPublica(BaseThrottle):
    def allow_request(self, request, view):
        if request.method not in SAFE_METHODS:
            return True
        if not throttle.too_many(request, "api-lectura", READS_PER_MINUTE):
            return True
        # Asked last: it reads the role in Supabase, which only a read over the limit needs.
        return is_panel_admin(request)
