from django.contrib import admin

from .models import CustomerProfile


@admin.register(CustomerProfile)
class CustomerProfileAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'get_email', 'phone', 'created_at')
    search_fields = ('full_name', 'user__email', 'phone')

    @admin.display(description='Email', ordering='user__email')
    def get_email(self, obj):
        return obj.user.email
