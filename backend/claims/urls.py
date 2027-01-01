from django.urls import path

from . import views

app_name = 'claims'

urlpatterns = [
    path('', views.claim_list, name='list'),
    path('add/', views.claim_create, name='create'),
    path('<int:pk>/', views.claim_detail, name='detail'),
    path('<int:pk>/document/', views.claim_document, name='document'),
    path('provider/', views.provider_claim_list, name='provider_list'),
    path('provider/<int:pk>/', views.provider_claim_detail, name='provider_detail'),
    path('provider/<int:pk>/document/', views.provider_claim_document, name='provider_document'),
    path('provider/<int:pk>/invoice/', views.provider_claim_invoice, name='provider_invoice'),
]
