from django.urls import path

from . import views

app_name = 'services'

urlpatterns = [
    path('services/providers/', views.find_providers, name='providers'),
    path('services/requests/', views.service_request_list, name='request_list'),
    path('services/requests/add/', views.service_request_create, name='request_create'),
    path('services/repair-history/', views.repair_history, name='repair_history'),
    path('provider/register/', views.provider_register, name='provider_register'),
    path('provider/login/', views.provider_login, name='provider_login'),
    path('provider/dashboard/', views.provider_dashboard, name='provider_dashboard'),
    path('provider/requests/', views.provider_requests, name='provider_requests'),
    path('provider/requests/<int:pk>/invoice/', views.provider_request_invoice, name='provider_request_invoice'),
    path('provider/services/', views.provider_services, name='provider_services'),
    path('provider/services/<int:pk>/delete/', views.provider_service_delete, name='provider_service_delete'),
    path('provider/profile/', views.provider_profile, name='provider_profile'),
    path('platform-admin/login/', views.admin_login, name='admin_login'),
    path('platform-admin/dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('platform-admin/users/', views.admin_user_management, name='admin_users'),
    path('platform-admin/providers/', views.admin_provider_list, name='admin_provider_list'),
    path('platform-admin/providers/<int:pk>/document/', views.admin_provider_document, name='admin_provider_document'),
    path('platform-admin/provider-management/', views.admin_provider_management, name='admin_provider_management'),
]
