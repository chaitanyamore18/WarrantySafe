from django.urls import path

from . import views

app_name = 'products'

urlpatterns = [
    path('', views.product_list, name='list'),
    path('add/', views.product_create, name='create'),
    path('warranty-tracking/', views.warranty_tracking, name='warranty_tracking'),
    path('invoices/', views.invoice_list, name='invoices'),
    path('<int:pk>/', views.product_detail, name='detail'),
    path('<int:pk>/edit/', views.product_edit, name='edit'),
    path('<int:pk>/invoice/', views.product_invoice_download, name='invoice'),
    path('<int:pk>/delete/', views.product_delete, name='delete'),
]
