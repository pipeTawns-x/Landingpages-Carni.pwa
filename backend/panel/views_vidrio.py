"""The glass switch of the panel: keeps in the session whether surfaces are glass or solid.

No JavaScript: the sidebar footer and the top bar each hold a small POST form (with the CSRF
token) whose button is a switch. The view stores `vidrio` or `solido` and goes back to the page
the person was on. `next` is only followed when it points to this same site; anything else (an
absolute URL of another host, a protocol-relative one, a `javascript:` one) goes to the Inicio.
`panel/base.html` reads the session and marks the document with `data-superficie`.
"""

from django.http import HttpResponseBadRequest
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from panel.access import panel_admin_required

SESSION_KEY = "panel_superficie"
CHOICES = ("vidrio", "solido")


@panel_admin_required
@require_POST
def superficie(request):
    """Store the surface the person chose and send them back where they were."""
    choice = request.POST.get("superficie", "")
    if choice not in CHOICES:
        return HttpResponseBadRequest("Superficie no válida.")
    request.session[SESSION_KEY] = choice

    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(
        target,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect("panel:inicio")
    return redirect(target)
