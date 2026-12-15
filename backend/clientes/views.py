"""The sign-up of a customer at the counter and the invitation to open a store account.

The cashier types the name and the WhatsApp, the customer accepts the privacy notice, and the
cashier sends the invitation by WhatsApp. The store calls no outside service: the page only builds
a `wa.me` link and the cashier presses send. Django never stores a password nor creates a user for
the customer, because the accounts of the store live in Supabase.

Both routes are wrapped in `panel_admin_required` first and then in the check of the HTTP method,
like the sale at the counter.
"""

from urllib.parse import quote

from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_safe

from clientes.forms import AltaClienteForm
from clientes.models import Cliente
from panel.access import panel_admin_required
from ventas.masks import mask_phone

STORE = "Carnicería El Señor de La Misericordia"
# The country code of Mexico: the customer is stored with ten digits and `wa.me` wants the prefix.
COUNTRY_CODE = "52"


def invitation_message(request, cliente):
    """The text the cashier sends: it names the customer and the address to create the account."""
    access = request.build_absolute_uri(reverse("ventas:acceso"))
    return (
        f"Hola {cliente.nombre}, te damos la bienvenida a {STORE}. "
        f"Crea tu cuenta de la tienda aquí: {access}"
    )


@panel_admin_required
@require_http_methods(["GET", "POST"])
def alta(request):
    form = AltaClienteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        cliente = form.registrar(request.user)
        if cliente is not None:
            return redirect("clientes:invitacion", pk=cliente.pk)
    return render(request, "clientes/alta.html", {"form": form, "registrado": form.registrado()})


@panel_admin_required
@require_safe
def invitacion(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    mensaje = invitation_message(request, cliente)
    enlace = f"https://wa.me/{COUNTRY_CODE}{cliente.whatsapp}?text={quote(mensaje, safe='')}"
    return render(
        request,
        "clientes/invitacion.html",
        {
            "cliente": cliente,
            "mensaje": mensaje,
            "enlace_whatsapp": enlace,
            "telefono_oculto": mask_phone(cliente.whatsapp),
        },
    )
