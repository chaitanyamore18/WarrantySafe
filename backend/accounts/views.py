from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from products.models import Product
from services.models import ServiceRequest

from .forms import CustomerLoginForm, CustomerProfileForm, CustomerRegistrationForm
from .models import CustomerProfile


def _split_full_name(full_name):
    parts = full_name.split(None, 1)
    first_name = parts[0][:150] if parts else ''
    last_name = parts[1][:150] if len(parts) > 1 else ''
    return first_name, last_name


def home_redirect(request):
    if request.user.is_authenticated:
        return redirect('accounts:dashboard')
    return redirect('accounts:login')


def customer_register(request):
    if request.user.is_authenticated:
        return redirect('accounts:dashboard')

    if request.method == 'POST':
        form = CustomerRegistrationForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            first_name, last_name = _split_full_name(data['full_name'])
            with transaction.atomic():
                user = User.objects.create_user(
                    username=data['email'],
                    email=data['email'],
                    password=data['password'],
                    first_name=first_name,
                    last_name=last_name,
                )
                CustomerProfile.objects.create(
                    user=user,
                    full_name=data['full_name'],
                    phone=data['phone'],
                    address=data['address'],
                )
            messages.success(
                request,
                'Your WarrantySafe customer account has been created. Please sign in to continue.',
            )
            return redirect('accounts:login')
        messages.error(request, 'Please correct the highlighted errors below.')
    else:
        form = CustomerRegistrationForm()

    return render(request, 'customer/register.html', {'form': form})


def customer_login(request):
    if request.user.is_authenticated:
        return redirect('accounts:dashboard')

    next_url = request.POST.get('next') or request.GET.get('next', '')

    if request.method == 'POST':
        form = CustomerLoginForm(request=request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            if not form.cleaned_data.get('remember_me'):
                request.session.set_expiry(0)
            display_name = (
                user.customer_profile.full_name
                if hasattr(user, 'customer_profile')
                else (user.get_full_name() or user.email or user.username)
            )
            messages.success(request, f'Welcome back, {display_name}!')
            if next_url and url_has_allowed_host_and_scheme(
                next_url, allowed_hosts={request.get_host()}
            ):
                return redirect(next_url)
            return redirect('accounts:dashboard')
    else:
        form = CustomerLoginForm(request=request, initial={'remember_me': True})

    return render(
        request,
        'customer/login.html',
        {'form': form, 'next': next_url},
    )


def customer_logout(request):
    if request.method == 'POST':
        logout(request)
        messages.success(request, 'You have been signed out safely.')
    return redirect('accounts:login')


@login_required
def customer_dashboard(request):
    profile = getattr(request.user, 'customer_profile', None)
    display_name = (
        profile.full_name
        if profile
        else (request.user.get_full_name() or request.user.email or request.user.username)
    )
    first_name = display_name.split()[0] if display_name else 'Customer'

    user_products = list(Product.objects.filter(owner=request.user))
    open_requests_count = ServiceRequest.objects.filter(
        customer=request.user
    ).exclude(status__in=['completed', 'rejected']).count()

    stats = {
        'total': len(user_products),
        'active': sum(1 for p in user_products if p.warranty_status == 'active'),
        'expiring_soon': sum(1 for p in user_products if p.warranty_status == 'expiring_soon'),
        'open_requests': open_requests_count,
    }

    context = {
        'profile': profile,
        'display_name': display_name,
        'first_name': first_name,
        'stats': stats,
        'recent_products': user_products[:4],
        'active_menu': 'dashboard',
    }
    return render(request, 'customer/dashboard.html', context)


@login_required
def customer_profile(request):
    profile, _ = CustomerProfile.objects.get_or_create(
        user=request.user,
        defaults={
            'full_name': request.user.get_full_name() or request.user.email or request.user.username,
            'phone': '',
            'address': '',
        },
    )

    if request.method == 'POST':
        form = CustomerProfileForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            first_name, last_name = _split_full_name(data['full_name'])
            request.user.first_name = first_name
            request.user.last_name = last_name
            request.user.save(update_fields=['first_name', 'last_name'])

            profile.full_name = data['full_name']
            profile.phone = data['phone']
            profile.address = data['address']
            profile.save(update_fields=['full_name', 'phone', 'address', 'updated_at'])
            messages.success(request, 'Your profile has been updated.')
            return redirect('accounts:profile')
        messages.error(request, 'Please correct the highlighted errors below.')
    else:
        form = CustomerProfileForm(
            initial={
                'full_name': profile.full_name,
                'phone': profile.phone,
                'address': profile.address,
            }
        )

    return render(
        request,
        'customer/profile.html',
        {
            'profile': profile,
            'form': form,
            'active_menu': 'profile',
        },
    )
