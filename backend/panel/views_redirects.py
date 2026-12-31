"""The pages the panel no longer has: they answer 301 to the section that holds them now.

Eduardo, 2026-12-22: «¿para qué quiero más vistas?». Entregas is a section of Pedidos; Compras and
Descuentos are sections of Inventario; Lealtad is Clientes; the Agenda is in the Asistente;
Productividad is called Trabajadores since 2026-12-31. The names and the addresses stay, so
`{% url %}` and old bookmarks still resolve.
Compras and Descuentos keep their POST actions at the same address: only the page moves. The guard
stays too: without a panel session a visitor goes to the login, never past it.
"""

from django.http import HttpResponsePermanentRedirect
from django.urls import reverse
from django.views.decorators.http import require_safe

from panel import views_compras, views_descuentos
from panel.access import panel_admin_required


def moved(target, rest="", *, post=None):
    """A view that answers 301 to `target` (a URL name) plus `rest` (a query or an #anchor).

    With `post`, a POST goes to that view and only the page moves.
    """

    @panel_admin_required
    @require_safe
    def page(request):
        return HttpResponsePermanentRedirect(reverse(target) + rest)

    if post is None:
        return page

    @panel_admin_required
    def view(request):
        return post(request) if request.method == "POST" else page(request)

    return view


entregas = moved("orders:board", "#entregas")
compras = moved("panel:inventario", "?seccion=entradas", post=views_compras.compras)
descuentos = moved("panel:inventario", "?seccion=descuentos", post=views_descuentos.descuentos)
lealtad = moved("panel:clientes")
agenda = moved("panel:asistente", "#agenda")
productividad = moved("panel:trabajadores")
