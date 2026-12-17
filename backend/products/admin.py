from django.contrib import admin

from .models import Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'brand',
        'category',
        'model_number',
        'owner',
        'purchase_date',
        'warranty_expiry_date',
    )
    list_filter = ('category', 'brand')
    search_fields = ('name', 'brand', 'model_number', 'owner__email')
