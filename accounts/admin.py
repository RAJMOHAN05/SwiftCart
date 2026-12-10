from django.contrib import admin

from .models import Address, Profile


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ["user", "label", "full_name", "city", "postal_code", "is_default"]
    list_filter = ["label", "is_default"]
    search_fields = ["user__username", "full_name", "city", "postal_code"]


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "phone", "phone_verified_at")
    search_fields = ("user__username", "user__email", "phone")
