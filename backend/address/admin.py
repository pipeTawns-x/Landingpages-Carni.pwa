"""Admin of the addresses. An address is personal data: only the admin site shows it."""

from django.contrib import admin

from address.models import Address


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ("street", "city", "state", "country", "postal_code")
    list_filter = ("state", "country")
    search_fields = ("street", "city", "postal_code")
