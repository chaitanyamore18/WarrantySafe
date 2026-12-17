from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from claims.models import WarrantyClaim
from products.models import Product

from .forms import (
    AdminLoginForm,
    ProviderLoginForm,
    ProviderProfileForm,
    ProviderRegistrationForm,
    ProviderServiceForm,
    ServiceRequestForm,
    ServiceRequestStatusForm,
)
from .models import ProviderService, ServiceProvider, ServiceRequest


def _split_name(full_name):
    parts = full_name.split(None, 1)
    first = parts[0][:150] if parts else ''
    last = parts[1][:150] if len(parts) > 1 else ''
    return first, last


@login_required
def find_providers(request):
    providers_qs = ServiceProvider.objects.filter(
        verification_status='verified'
    ).prefetch_related('offered_services')

    q = request.GET.get('q', '').strip()
    brand = request.GET.get('brand', '').strip()
    category = request.GET.get('category', '').strip()
    location = request.GET.get('location', '').strip()

    if q:
        providers_qs = providers_qs.filter(
            Q(business_name__icontains=q)
            | Q(services_summary__icontains=q)
            | Q(supported_brands__icontains=q)
        )
    if brand:
        providers_qs = providers_qs.filter(
            Q(supported_brands__icontains=brand)
            | Q(offered_services__supported_brand__icontains=brand)
        ).distinct()
    if category:
        providers_qs = providers_qs.filter(
            offered_services__category__iexact=category
        ).distinct()
    if location:
        providers_qs = providers_qs.filter(city__iexact=location)

    providers = list(providers_qs)

    all_verified = ServiceProvider.objects.filter(verification_status='verified')
    brand_set = set()
    for p in all_verified:
        brand_set.update(p.brand_list)
    locations = sorted(
        {c for c in all_verified.values_list('city', flat=True) if c}
    )

    return render(
        request,
        'customer/providers_list.html',
        {
            'providers': providers,
            'brands': sorted(brand_set),
            'categories': [c[0] for c in Product.CATEGORY_CHOICES],
            'locations': locations,
            'filters': {
                'q': q,
                'brand': brand,
                'category': category,
                'location': location,
            },
            'active_menu': 'providers',
        },
    )


@login_required
def service_request_list(request):
    requests_qs = ServiceRequest.objects.filter(
        customer=request.user
    ).select_related('product', 'provider')
    all_requests = list(requests_qs)

    stats = {
        'total': len(all_requests),
        'pending': sum(1 for r in all_requests if r.status == 'pending'),
        'active': sum(1 for r in all_requests if r.status in {'accepted', 'in_progress'}),
        'completed': sum(1 for r in all_requests if r.status == 'completed'),
    }

    status_filter = request.GET.get('status', '').strip()
    filtered = all_requests
    if status_filter in {'pending', 'accepted', 'in_progress', 'completed', 'rejected'}:
        filtered = [r for r in filtered if r.status == status_filter]

    return render(
        request,
        'customer/service_requests_list.html',
        {
            'service_requests': filtered,
            'stats': stats,
            'status_filter': status_filter,
            'active_menu': 'requests',
        },
    )


@login_required
def service_request_create(request):
    initial = {}
    if request.GET.get('provider', '').isdigit():
        initial['provider'] = request.GET.get('provider')
    if request.GET.get('product', '').isdigit():
        initial['product'] = request.GET.get('product')

    if request.method == 'POST':
        form = ServiceRequestForm(request.user, request.POST)
        if form.is_valid():
            data = form.cleaned_data
            sr = ServiceRequest.objects.create(
                customer=request.user,
                product=data['product'],
                provider=data['provider'],
                issue_description=data['issue_description'],
            )
            messages.success(
                request,
                f'Service request {sr.reference_code} sent to {sr.provider.business_name}.',
            )
            return redirect('services:request_list')
        messages.error(request, 'Please correct the highlighted errors below.')
    else:
        form = ServiceRequestForm(request.user, initial=initial)

    return render(
        request,
        'customer/service_request_form.html',
        {
            'form': form,
            'has_products': Product.objects.filter(owner=request.user).exists(),
            'has_providers': ServiceProvider.objects.filter(verification_status='verified').exists(),
            'active_menu': 'requests',
        },
    )


@login_required
def repair_history(request):
    history = ServiceRequest.objects.filter(
        customer=request.user,
        status__in=['completed', 'rejected'],
    ).select_related('product', 'provider')
    return render(
        request,
        'customer/repair_history.html',
        {
            'history': history,
            'active_menu': 'history',
        },
    )


def provider_register(request):
    if request.user.is_authenticated and hasattr(request.user, 'provider_profile'):
        return redirect('services:provider_dashboard')

    if request.method == 'POST':
        form = ProviderRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            data = form.cleaned_data
            first, last = _split_name(data['contact_name'])
            with transaction.atomic():
                user = User.objects.create_user(
                    username=data['email'],
                    email=data['email'],
                    password=data['password'],
                    first_name=first,
                    last_name=last,
                )
                provider = ServiceProvider.objects.create(
                    user=user,
                    contact_name=data['contact_name'],
                    phone=data['phone'],
                    business_name=data['business_name'],
                    city=data['city'],
                    address=data['address'],
                    services_summary=data['services_summary'],
                    supported_brands=data['supported_brands'],
                    verification_document=data['verification_document'],
                )
                primary_brand = (
                    provider.brand_list[0][:100]
                    if provider.brand_list
                    else data['supported_brands'][:100]
                )
                initial_services = [
                    item.strip()
                    for item in data['services_summary'].replace('\n', ',').split(',')
                    if item.strip()
                ]
                for svc_name in initial_services[:10]:
                    ProviderService.objects.create(
                        provider=provider,
                        service_name=svc_name[:150],
                        category='Other',
                        supported_brand=primary_brand,
                        description=f'Added from provider registration ({data["supported_brands"]}).',
                    )
            messages.success(
                request,
                'Provider registration submitted! Your account is pending admin verification.',
            )
            return redirect('services:provider_login')
        messages.error(request, 'Please correct the highlighted errors below.')
    else:
        form = ProviderRegistrationForm()

    return render(request, 'provider/register.html', {'form': form})


def provider_login(request):
    if request.user.is_authenticated and hasattr(request.user, 'provider_profile'):
        return redirect('services:provider_dashboard')

    if request.method == 'POST':
        form = ProviderLoginForm(request=request, data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
            messages.success(request, 'Welcome to the WarrantySafe Service Provider Portal.')
            return redirect('services:provider_dashboard')
    else:
        form = ProviderLoginForm(request=request)

    return render(request, 'provider/login.html', {'form': form})


@login_required
def provider_dashboard(request):
    provider = getattr(request.user, 'provider_profile', None)
    if provider is None:
        messages.error(request, 'This page is restricted to Service Provider accounts.')
        return redirect('accounts:dashboard')

    service_form = ProviderServiceForm()

    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'add_service':
            service_form = ProviderServiceForm(request.POST)
            if service_form.is_valid():
                svc = service_form.save(commit=False)
                svc.provider = provider
                svc.save()
                messages.success(request, f'Service "{svc.service_name}" added.')
                return redirect('services:provider_dashboard')
            messages.error(request, 'Please check the service form errors.')
        elif action == 'update_status':
            req_id = request.POST.get('request_id')
            sr = get_object_or_404(ServiceRequest, pk=req_id, provider=provider)
            status_form = ServiceRequestStatusForm(request.POST)
            if status_form.is_valid():
                sr.status = status_form.cleaned_data['status']
                sr.provider_notes = status_form.cleaned_data['provider_notes']
                sr.save(update_fields=['status', 'provider_notes', 'updated_at'])
                messages.success(
                    request,
                    f'Request {sr.reference_code} updated to {sr.get_status_display()}.',
                )
                return redirect('services:provider_dashboard')

    incoming_requests = list(
        provider.incoming_requests.select_related('product', 'customer', 'customer__customer_profile')
    )
    offered_services = list(provider.offered_services.all())

    stats = {
        'total': len(incoming_requests),
        'pending': sum(1 for r in incoming_requests if r.status == 'pending'),
        'in_progress': sum(1 for r in incoming_requests if r.status in {'accepted', 'in_progress'}),
        'completed': sum(1 for r in incoming_requests if r.status == 'completed'),
    }

    return render(
        request,
        'provider/dashboard.html',
        {
            'provider': provider,
            'incoming_requests': incoming_requests[:5],
            'offered_services': offered_services,
            'service_form': service_form,
            'stats': stats,
            'active_menu': 'dashboard',
        },
    )


@login_required
def provider_requests(request):
    provider = getattr(request.user, 'provider_profile', None)
    if provider is None:
        messages.error(request, 'This page is restricted to Service Provider accounts.')
        return redirect('accounts:dashboard')

    if request.method == 'POST':
        req_id = request.POST.get('request_id')
        sr = get_object_or_404(ServiceRequest, pk=req_id, provider=provider)
        status_form = ServiceRequestStatusForm(request.POST)
        if status_form.is_valid():
            sr.status = status_form.cleaned_data['status']
            sr.provider_notes = status_form.cleaned_data['provider_notes']
            sr.save(update_fields=['status', 'provider_notes', 'updated_at'])
            messages.success(
                request,
                f'Request {sr.reference_code} updated to {sr.get_status_display()}.',
            )
            return redirect('services:provider_requests')
        messages.error(request, 'Invalid status update.')

    status_filter = request.GET.get('status', '').strip()
    requests_qs = provider.incoming_requests.select_related(
        'product', 'customer', 'customer__customer_profile'
    )
    if status_filter in {'pending', 'accepted', 'in_progress', 'completed', 'rejected'}:
        requests_qs = requests_qs.filter(status=status_filter)

    return render(
        request,
        'provider/requests.html',
        {
            'provider': provider,
            'incoming_requests': requests_qs,
            'status_filter': status_filter,
            'active_menu': 'requests',
        },
    )


@login_required
def provider_services(request):
    provider = getattr(request.user, 'provider_profile', None)
    if provider is None:
        messages.error(request, 'This page is restricted to Service Provider accounts.')
        return redirect('accounts:dashboard')

    if request.method == 'POST':
        form = ProviderServiceForm(request.POST)
        if form.is_valid():
            svc = form.save(commit=False)
            svc.provider = provider
            svc.save()
            messages.success(request, f'Service "{svc.service_name}" added.')
            return redirect('services:provider_services')
        messages.error(request, 'Please check the service form errors.')
    else:
        form = ProviderServiceForm()

    return render(
        request,
        'provider/services.html',
        {
            'provider': provider,
            'offered_services': provider.offered_services.all(),
            'service_form': form,
            'active_menu': 'services',
        },
    )


@login_required
def provider_service_delete(request, pk):
    provider = getattr(request.user, 'provider_profile', None)
    if provider is None:
        return redirect('accounts:dashboard')
    svc = get_object_or_404(ProviderService, pk=pk, provider=provider)
    if request.method == 'POST':
        name = svc.service_name
        svc.delete()
        messages.success(request, f'Service "{name}" removed.')
    return redirect('services:provider_services')


@login_required
def provider_profile(request):
    provider = getattr(request.user, 'provider_profile', None)
    if provider is None:
        messages.error(request, 'This page is restricted to Service Provider accounts.')
        return redirect('accounts:dashboard')

    if request.method == 'POST':
        form = ProviderProfileForm(request.POST, instance=provider)
        if form.is_valid():
            form.save()
            messages.success(request, 'Business profile updated successfully.')
            return redirect('services:provider_profile')
        messages.error(request, 'Please correct the highlighted errors below.')
    else:
        form = ProviderProfileForm(instance=provider)

    return render(
        request,
        'provider/profile.html',
        {
            'provider': provider,
            'form': form,
            'active_menu': 'profile',
        },
    )


def _is_staff_user(user):
    return user.is_authenticated and user.is_staff


def admin_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect('services:admin_dashboard')

    if request.method == 'POST':
        form = AdminLoginForm(request=request, data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
            messages.success(request, 'Signed in to WarrantySafe Admin Console.')
            return redirect('services:admin_dashboard')
    else:
        form = AdminLoginForm(request=request)

    return render(request, 'admin/login.html', {'form': form})


@user_passes_test(_is_staff_user, login_url='services:admin_login')
def admin_dashboard(request):
    customers_count = User.objects.filter(
        is_staff=False,
        provider_profile__isnull=True,
    ).count()
    providers_qs = ServiceProvider.objects.all()
    verified_count = providers_qs.filter(verification_status='verified').count()
    pending_providers = list(providers_qs.filter(verification_status='pending'))
    active_requests_count = ServiceRequest.objects.exclude(
        status__in=['completed', 'rejected']
    ).count()
    completed_repairs_count = ServiceRequest.objects.filter(status='completed').count()

    return render(
        request,
        'admin/dashboard.html',
        {
            'stats': {
                'customers': customers_count,
                'verified_providers': verified_count,
                'pending_verifications': len(pending_providers),
                'active_requests': active_requests_count,
                'products': Product.objects.count(),
                'claims': WarrantyClaim.objects.count(),
                'completed_repairs': completed_repairs_count,
            },
            'pending_providers': pending_providers[:5],
            'pending_badge_count': len(pending_providers),
            'active_menu': 'dashboard',
        },
    )


@user_passes_test(_is_staff_user, login_url='services:admin_login')
def admin_user_management(request):
    if request.method == 'POST':
        user_id = request.POST.get('user_id')
        target = get_object_or_404(
            User,
            pk=user_id,
            is_staff=False,
            provider_profile__isnull=True,
        )
        target.is_active = not target.is_active
        target.save(update_fields=['is_active'])
        state_label = 'activated' if target.is_active else 'suspended'
        messages.success(request, f'Customer account {target.email or target.username} {state_label}.')
        return redirect('services:admin_users')

    base_qs = User.objects.filter(
        is_staff=False,
        provider_profile__isnull=True,
    ).select_related('customer_profile').order_by('-date_joined')

    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()

    all_customers = list(base_qs)
    stats = {
        'total': len(all_customers),
        'active': sum(1 for u in all_customers if u.is_active),
        'suspended': sum(1 for u in all_customers if not u.is_active),
    }

    customers = all_customers
    if q:
        q_lower = q.lower()
        customers = [
            u
            for u in customers
            if q_lower in (u.email or '').lower()
            or q_lower in (u.get_full_name() or '').lower()
            or q_lower in (
                u.customer_profile.full_name.lower() if hasattr(u, 'customer_profile') else ''
            )
        ]
    if status_filter == 'active':
        customers = [u for u in customers if u.is_active]
    elif status_filter == 'suspended':
        customers = [u for u in customers if not u.is_active]

    pending_badge_count = ServiceProvider.objects.filter(verification_status='pending').count()
    return render(
        request,
        'admin/users.html',
        {
            'customers': customers,
            'stats': stats,
            'filters': {'q': q, 'status': status_filter},
            'pending_badge_count': pending_badge_count,
            'active_menu': 'users',
        },
    )


@user_passes_test(_is_staff_user, login_url='services:admin_login')
def admin_provider_list(request):
    if request.method == 'POST':
        provider_id = request.POST.get('provider_id')
        decision = request.POST.get('decision')
        provider = get_object_or_404(ServiceProvider, pk=provider_id)
        if decision in {'verified', 'rejected', 'pending'}:
            provider.verification_status = decision
            provider.save(update_fields=['verification_status', 'updated_at'])
            messages.success(
                request,
                f'{provider.business_name} marked as {provider.get_verification_status_display()}.',
            )
        return redirect('services:admin_provider_list')

    providers = list(ServiceProvider.objects.select_related('user').all())
    pending_providers = [p for p in providers if p.verification_status == 'pending']
    selected_id = request.GET.get('selected', '').strip()
    selected_provider = None
    if selected_id.isdigit():
        selected_provider = next((p for p in providers if p.pk == int(selected_id)), None)
    if selected_provider is None:
        selected_provider = pending_providers[0] if pending_providers else (providers[0] if providers else None)

    stats = {
        'total': len(providers),
        'pending': len(pending_providers),
        'verified': sum(1 for p in providers if p.verification_status == 'verified'),
        'rejected': sum(1 for p in providers if p.verification_status == 'rejected'),
    }
    return render(
        request,
        'admin/provider_verification.html',
        {
            'providers': providers,
            'pending_providers': pending_providers,
            'selected_provider': selected_provider,
            'stats': stats,
            'pending_badge_count': len(pending_providers),
            'active_menu': 'verification',
        },
    )


@user_passes_test(_is_staff_user, login_url='services:admin_login')
def admin_provider_document(request, pk):
    provider = get_object_or_404(ServiceProvider, pk=pk)
    if not provider.verification_document:
        raise Http404('No verification document uploaded.')
    as_attachment = request.GET.get('download') == '1'
    return FileResponse(
        provider.verification_document.open('rb'),
        as_attachment=as_attachment,
        filename=provider.verification_document_filename,
    )


@user_passes_test(_is_staff_user, login_url='services:admin_login')
def admin_provider_management(request):
    if request.method == 'POST':
        provider_id = request.POST.get('provider_id')
        decision = request.POST.get('decision')
        provider = get_object_or_404(ServiceProvider, pk=provider_id)
        if decision in {'verified', 'rejected'}:
            provider.verification_status = decision
            provider.save(update_fields=['verification_status', 'updated_at'])
            messages.success(
                request,
                f'{provider.business_name} updated to {provider.get_verification_status_display()}.',
            )
        return redirect('services:admin_provider_management')

    all_providers = list(ServiceProvider.objects.select_related('user').all())
    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()

    providers = all_providers
    if q:
        q_lower = q.lower()
        providers = [
            p
            for p in providers
            if q_lower in p.business_name.lower()
            or q_lower in p.contact_name.lower()
            or q_lower in p.city.lower()
        ]
    if status_filter in {'verified', 'rejected', 'pending'}:
        providers = [p for p in providers if p.verification_status == status_filter]

    pending_badge_count = sum(1 for p in all_providers if p.verification_status == 'pending')
    return render(
        request,
        'admin/provider_management.html',
        {
            'providers': providers,
            'stats': {
                'verified': sum(1 for p in all_providers if p.verification_status == 'verified'),
                'suspended': sum(1 for p in all_providers if p.verification_status == 'rejected'),
                'completed_repairs': ServiceRequest.objects.filter(status='completed').count(),
            },
            'filters': {'q': q, 'status': status_filter},
            'pending_badge_count': pending_badge_count,
            'active_menu': 'provider_mgmt',
        },
    )
