"""Admin of the orders.

The model is registered with `admin.site.register(Order, OrderAdmin)`, with the options the
store needs.
"""

from django.contrib import admin

from order_manager.models import Order


class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "cart", "total", "supabase_order_id", "created_at")
    list_filter = ("created_at",)
    date_hierarchy = "created_at"
    # The id of the real order, whole or its first characters (what the staff says out loud).
    search_fields = ("supabase_order_id",)
    list_select_related = ("cart",)

    def get_readonly_fields(self, request, obj=None):
        # The day it was charged is not typed, so the form that adds one leaves it out.
        return () if obj is None else ("created_at",)

    def has_change_permission(self, request, obj=None):
        # An order is a snapshot of what the store charged, linked to the real order once. It is
        # typed when it is added; after that its page shows it and has nothing to save.
        return False

    def has_delete_permission(self, request, obj=None):
        # The order is the evidence of a sale, and its ticket goes with it: neither is deleted.
        return False


admin.site.register(Order, OrderAdmin)
