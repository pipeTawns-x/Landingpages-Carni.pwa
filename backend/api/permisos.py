"""Who may use each window of the API."""

from rest_framework.permissions import SAFE_METHODS, BasePermission

from panel.access import is_panel_admin, only_looks


class SoloLaAdministradoraEscribe(BasePermission):
    """Anyone reads; writing takes the same session that opens the panel.

    `is_panel_admin` reads the role in Supabase on every request, so taking it away there closes
    this window at once. A review invite looks and does not write. The CSRF check of a session is
    `SessionAuthentication`'s.
    """

    message = "Solo la administradora puede cambiar el catálogo."

    def has_permission(self, request, view) -> bool:
        if request.method in SAFE_METHODS:
            return True
        return is_panel_admin(request) and not only_looks(request)
