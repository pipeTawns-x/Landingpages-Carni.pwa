"""Admin of the sales app: a read-only window on the real order.

`panel_orders` is a view that Supabase owns, so the admin only looks at it: nothing is added,
changed or deleted through it. It shows the money and the state of an order and never who bought
it. The customer's name, address and notes stay out, the query does not even load them, and the
phone is masked to its last four digits in the list and on the page of the order.
"""

from django.contrib import admin

from ventas.masks import mask_phone
from ventas.models import PanelOrder

# What the admin shows of a real order: an allowlist, so a column added to the view later is not
# shown (or loaded) until someone decides it should be.
SHOWN = (
    "order_id",
    "daily_number",
    "status",
    "channel",
    "delivery_type",
    "payment_method",
    "currency",
    "total_mxn",
    "created_at",
    "updated_at",
    "ready_at",
    "second_batch",
)


@admin.register(PanelOrder)
class PanelOrderAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "status",
        "total_mxn",
        "delivery_type",
        "phone_masked",
        "daily_number",
    )
    fields = (*SHOWN[:8], "phone_masked", *SHOWN[8:])
    readonly_fields = ("phone_masked",)

    def get_queryset(self, request):
        # The phone is loaded to be masked; the name, the address, the notes and the lines are not.
        return super().get_queryset(request).only(*SHOWN, "customer_phone")

    def lookup_allowed(self, lookup, value, request):
        # The address bar can filter a list by any column, so what is hidden must not answer there:
        # `?customer_phone__startswith=4` would give the phone away one digit at a time.
        return lookup.split("__")[0] in SHOWN and super().lookup_allowed(lookup, value, request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="teléfono")
    def phone_masked(self, order):
        return mask_phone(order.customer_phone)
