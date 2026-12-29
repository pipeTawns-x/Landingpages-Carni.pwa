"""Who may use each window of the API."""

from rest_framework.permissions import SAFE_METHODS, BasePermission

from panel.access import is_panel_admin


class SoloLaAdministradoraEscribe(BasePermission):
    """Anyone reads; writing takes the same session that opens the panel.

    `is_panel_admin` reads the role in Supabase on every request, so taking it away there closes
    this window at once. The CSRF check of a session is `SessionAuthentication`'s.
    """

    message = "Solo la administradora puede cambiar el catálogo."

    def has_permission(self, request, view) -> bool:
        return request.method in SAFE_METHODS or is_panel_admin(request)
