"""Admin of the billing profiles."""

from django.contrib import admin

from billing_profile.models import BillingProfile


@admin.register(BillingProfile)
class BillingProfileAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "address")
    list_select_related = ("user", "address")
    search_fields = ("user__username", "address__street", "address__postal_code")
