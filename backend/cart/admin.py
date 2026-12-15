"""Admin of the tickets of the counter: a ticket and its lines on one page.

A ticket that has its order is the evidence of a sale, so the admin shows it and never rewrites it.
"""

from django.contrib import admin
from django.db.models import Count

from cart.models import Cart, CartItem


def is_charged(cart):
    return cart is not None and hasattr(cart, "order")


class CartItemInline(admin.TabularInline):
    model = CartItem
    extra = 0
    # A search box instead of a list with the whole catalogue on every line.
    autocomplete_fields = ("product",)

    def has_add_permission(self, request, obj):
        return not is_charged(obj) and super().has_add_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return not is_charged(obj) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return not is_charged(obj) and super().has_delete_permission(request, obj)


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "lines", "charged")
    list_select_related = ("user", "order")
    search_fields = ("user__username",)
    inlines = (CartItemInline,)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(lines_total=Count("cartitem"))

    def has_change_permission(self, request, obj=None):
        return not is_charged(obj) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return not is_charged(obj) and super().has_delete_permission(request, obj)

    @admin.display(description="líneas", ordering="lines_total")
    def lines(self, cart):
        return cart.lines_total

    @admin.display(description="cobrado", boolean=True)
    def charged(self, cart):
        return is_charged(cart)
