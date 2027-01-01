from django.contrib import admin

from .models import WarrantyClaim


@admin.register(WarrantyClaim)
class WarrantyClaimAdmin(admin.ModelAdmin):
    list_display = ('id', 'product', 'provider', 'customer', 'issue_reason', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('product__name', 'provider__business_name', 'issue_reason', 'customer__email')
