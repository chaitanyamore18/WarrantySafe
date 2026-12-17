from django.contrib import admin

from .models import ProviderService, ServiceProvider, ServiceRequest


@admin.register(ServiceProvider)
class ServiceProviderAdmin(admin.ModelAdmin):
    list_display = ('business_name', 'contact_name', 'phone', 'city', 'verification_status', 'created_at')
    list_filter = ('verification_status', 'city')
    search_fields = ('business_name', 'contact_name', 'supported_brands', 'user__email')


@admin.register(ProviderService)
class ProviderServiceAdmin(admin.ModelAdmin):
    list_display = ('service_name', 'provider', 'category', 'supported_brand', 'created_at')
    list_filter = ('category', 'supported_brand')
    search_fields = ('service_name', 'provider__business_name', 'supported_brand')


@admin.register(ServiceRequest)
class ServiceRequestAdmin(admin.ModelAdmin):
    list_display = ('id', 'product', 'customer', 'provider', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('product__name', 'customer__email', 'provider__business_name')
