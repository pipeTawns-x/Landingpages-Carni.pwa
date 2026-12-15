"""Admin of the catalogue product, read-only.

The proxy is the catalogue the store really sells, so it is only shown here: nothing is added,
changed or deleted through it. The catalogue is edited in the admin of `inventory`, which keeps
the rules of the store (a confirmed price change, a product with orders deactivated, not deleted).
"""

from django.contrib import admin

from product.models import Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "price_per_kg", "price_unit", "stock", "is_active")
    list_filter = ("is_active", "category")
    list_select_related = ("category",)
    search_fields = ("name", "description")
    fields = (
        "name",
        "category",
        "description",
        "price_per_kg",
        "price_unit",
        "stock",
        "is_active",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
