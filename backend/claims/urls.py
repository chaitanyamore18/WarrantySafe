from django.urls import path

from . import views

app_name = 'claims'

urlpatterns = [
    path('', views.claim_list, name='list'),
    path('add/', views.claim_create, name='create'),
    path('<int:pk>/', views.claim_detail, name='detail'),
    path('<int:pk>/document/', views.claim_document, name='document'),
    path('admin/', views.admin_claim_list, name='admin_list'),
    path('admin/<int:pk>/', views.admin_claim_detail, name='admin_detail'),
    path('admin/<int:pk>/document/', views.admin_claim_document, name='admin_document'),
    path('admin/<int:pk>/invoice/', views.admin_claim_invoice, name='admin_invoice'),
]
