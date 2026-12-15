"""Admin of the customers: a window on who registered, with the phone masked.

The sign-up belongs to the counter, where the privacy notice is accepted, so nothing is added or
changed here. Deleting stays possible: a customer may ask for their data to be erased.
"""

from django.contrib import admin

from clientes.models import Cliente
from ventas.masks import mask_phone


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ("nombre", "whatsapp_enmascarado", "creado_el", "registrado_por")
    fields = (
        "nombre",
        "whatsapp_enmascarado",
        "aviso_aceptado_el",
        "registrado_por",
        "creado_el",
    )
    readonly_fields = fields
    search_fields = ("nombre",)
    list_select_related = ("registrado_por",)

    def lookup_allowed(self, lookup, value, request):
        # The address bar can filter a list by any field, so the masked one must not answer there:
        # `?whatsapp__startswith=4` would give it away one digit at a time.
        return not lookup.startswith("whatsapp") and super().lookup_allowed(lookup, value, request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.display(description="WhatsApp")
    def whatsapp_enmascarado(self, cliente):
        return mask_phone(cliente.whatsapp)
