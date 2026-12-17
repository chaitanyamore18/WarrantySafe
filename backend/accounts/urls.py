from django.urls import path

from . import views

app_name = 'accounts'

urlpatterns = [
    path('', views.home_redirect, name='home'),
    path('login/', views.customer_login, name='login'),
    path('register/', views.customer_register, name='register'),
    path('logout/', views.customer_logout, name='logout'),
    path('dashboard/', views.customer_dashboard, name='dashboard'),
    path('profile/', views.customer_profile, name='profile'),
]
