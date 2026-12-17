from django.urls import path

from . import views

app_name = 'claims'

urlpatterns = [
    path('', views.claim_list, name='list'),
    path('add/', views.claim_create, name='create'),
    path('<int:pk>/', views.claim_detail, name='detail'),
    path('<int:pk>/document/', views.claim_document, name='document'),
]
