from django.contrib import admin
from .models import Coupon

@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ["code", "discount", "valid_from", "valid_to", "active", "first_order_only"]
    list_filter = ["active", "first_order_only", "valid_from", "valid_to"]
    search_fields = ["code"]
