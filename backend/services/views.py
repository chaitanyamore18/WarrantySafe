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
    MessageForm,
    ProviderLoginForm,
    ProviderProfileForm,
    ProviderRegistrationForm,
    ProviderServiceForm,
    ServiceRequestForm,
    ServiceRequestStatusForm,
)
from .models import (
    BrandAuthorisation,
    Conversation,
    Message,
    ProviderService,
    ServiceProvider,
    ServiceRequest,
)


def _split_name(full_name):
    parts = full_name.split(None, 1)
    first = parts[0][:150] if parts else ''
    last = parts[1][:150] if len(parts) > 1 else ''
    return first, last


def _sync_brand_authorisations(provider):
    """Create BrandAuthorisation entries for authorised providers per supported brand."""
    if provider.provider_type != 'authorised':
        return
    for brand in provider.brand_list:
        existing = provider.brand_authorisations.filter(brand__iexact=brand).first()
        if existing is None:
            BrandAuthorisation.objects.create(provider=provider, brand=brand)


def _get_eligible_warranty_providers(product):
    """Return verified manufacturer-authorised providers approved for the product's brand and category."""
    return (
        ServiceProvider.objects.filter(
            verification_status='verified',
            provider_type='authorised',
            brand_authorisations__brand__iexact=product.brand.strip(),
            brand_authorisations__status='approved',
        )
        .filter(
            Q(product_categories__icontains=product.category)
            | Q(offered_services__category__iexact=product.category)
        )
        .distinct()
    )


@login_required
def find_providers(request):
    all_verified = list(
        ServiceProvider.objects.filter(verification_status='verified')
        .prefetch_related('offered_services', 'brand_authorisations')
    )

    q = request.GET.get('q', '').strip()
    brand = request.GET.get('brand', '').strip()
    category = request.GET.get('category', '').strip()
    location = request.GET.get('location', '').strip()
    provider_type = request.GET.get('provider_type', '').strip()

    providers = []
    q_lower = q.lower()
    brand_lower = brand.lower()
    category_lower = category.lower()
    location_lower = location.lower()

    for p in all_verified:
        if q_lower:
            haystack = ' '.join(
                [
                    p.business_name,
                    p.services_summary,
                    p.supported_brands,
                    p.product_categories,
                    p.city,
                ]
            ).lower()
            if q_lower not in haystack:
                continue

        if brand_lower:
            provider_brands = {b.lower() for b in p.brand_list}
            service_brands = {s.supported_brand.strip().lower() for s in p.offered_services.all()}
            if brand_lower not in provider_brands and brand_lower not in service_brands:
                continue

        if category_lower:
            provider_cats = {c.lower() for c in p.category_list}
            service_cats = {s.category.strip().lower() for s in p.offered_services.all()}
            if category_lower not in provider_cats and category_lower not in service_cats:
                continue

        if location_lower and p.city.strip().lower() != location_lower:
            continue

        if provider_type in {'authorised', 'independent'} and p.provider_type != provider_type:
            continue

        providers.append(p)

    brand_set = set()
    for p in all_verified:
        brand_set.update(p.brand_list)
    locations = sorted({p.city.strip() for p in all_verified if p.city.strip()})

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
                'provider_type': provider_type,
            },
            'has_active_filters': any([q, brand, category, location, provider_type]),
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
    claim = None
    claim_id = (request.POST.get('claim_id') or request.GET.get('claim', '')).strip()
    if claim_id.isdigit():
        claim = get_object_or_404(
            WarrantyClaim.objects.select_related('product'),
            pk=int(claim_id),
            customer=request.user,
        )
        if claim.status != 'approved':
            messages.error(
                request,
                'Service requests under warranty can only be started after the claim is approved.',
            )
            return redirect('claims:detail', pk=claim.pk)

    eligible_providers = None
    if claim is not None:
        eligible_providers = _get_eligible_warranty_providers(claim.product)

    initial = {}
    if claim is not None:
        initial['product'] = claim.product_id
        if claim.provider_id:
            initial['provider'] = claim.provider_id
        initial['issue_description'] = f'[{claim.claim_code}] {claim.issue_reason}: {claim.claim_description}'
    else:
        if request.GET.get('provider', '').isdigit():
            initial['provider'] = request.GET.get('provider')
        if request.GET.get('product', '').isdigit():
            initial['product'] = request.GET.get('product')

    if request.method == 'POST':
        post_data = request.POST.copy()
        if claim is not None:
            post_data['product'] = str(claim.product_id)
        form = ServiceRequestForm(
            request.user,
            post_data,
            eligible_providers=eligible_providers,
        )
        if form.is_valid():
            data = form.cleaned_data
            sr = ServiceRequest.objects.create(
                customer=request.user,
                product=data['product'],
                provider=data['provider'],
                warranty_claim=claim,
                repair_type='warranty' if claim is not None else 'general',
                issue_description=data['issue_description'],
            )
            messages.success(
                request,
                f'Service request {sr.reference_code} sent to {sr.provider.business_name}.',
            )
            return redirect('services:request_list')
        messages.error(request, 'Please correct the highlighted errors below.')
    else:
        form = ServiceRequestForm(
            request.user,
            initial=initial,
            eligible_providers=eligible_providers,
        )

    has_eligible_providers = (
        eligible_providers.exists()
        if eligible_providers is not None
        else ServiceProvider.objects.filter(verification_status='verified').exists()
    )

    return render(
        request,
        'customer/service_request_form.html',
        {
            'form': form,
            'claim': claim,
            'has_products': Product.objects.filter(owner=request.user).exists(),
            'has_providers': has_eligible_providers,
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
                categories_list = data['product_categories']
                provider = ServiceProvider.objects.create(
                    user=user,
                    provider_type=data['provider_type'],
                    contact_name=data['contact_name'],
                    phone=data['phone'],
                    business_name=data['business_name'],
                    city=data['city'],
                    address=data['address'],
                    services_summary=data['services_summary'],
                    product_categories=', '.join(categories_list),
                    supported_brands=data['supported_brands'],
                    verification_document=data['verification_document'],
                )
                _sync_brand_authorisations(provider)
                primary_brand = (
                    provider.brand_list[0][:100]
                    if provider.brand_list
                    else data['supported_brands'][:100]
                )
                primary_category = categories_list[0] if categories_list else 'Other'
                initial_services = [
                    item.strip()
                    for item in data['services_summary'].replace('\n', ',').split(',')
                    if item.strip()
                ]
                for svc_name in initial_services[:10]:
                    ProviderService.objects.create(
                        provider=provider,
                        service_name=svc_name[:150],
                        category=primary_category,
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


def _apply_service_request_status(sr, status_form):
    """Persist provider status/notes and mark any linked warranty claim completed."""
    sr.status = status_form.cleaned_data['status']
    sr.provider_notes = status_form.cleaned_data['provider_notes']
    sr.save(update_fields=['status', 'provider_notes', 'updated_at'])
    if sr.status == 'completed' and sr.warranty_claim and sr.warranty_claim.status != 'completed':
        sr.warranty_claim.status = 'completed'
        sr.warranty_claim.save(update_fields=['status', 'updated_at'])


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
                _apply_service_request_status(sr, status_form)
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

    recent_claims = []
    claim_stats = {'total': 0, 'pending': 0, 'approved': 0}
    if provider.is_authorised_provider:
        all_claims = list(
            provider.warranty_claims.select_related(
                'product', 'customer', 'customer__customer_profile'
            )
        )
        recent_claims = all_claims[:5]
        claim_stats = {
            'total': len(all_claims),
            'pending': sum(1 for c in all_claims if c.status in {'pending', 'under_review'}),
            'approved': sum(1 for c in all_claims if c.status == 'approved'),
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
            'recent_claims': recent_claims,
            'claim_stats': claim_stats,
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
            _apply_service_request_status(sr, status_form)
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
def provider_request_invoice(request, pk):
    provider = getattr(request.user, 'provider_profile', None)
    if provider is None:
        raise Http404('Provider access required.')
    sr = get_object_or_404(
        ServiceRequest.objects.select_related('product'),
        pk=pk,
        provider=provider,
    )
    if not sr.product.invoice_file:
        raise Http404('No purchase invoice uploaded for this product.')
    as_attachment = request.GET.get('download') == '1'
    return FileResponse(
        sr.product.invoice_file.open('rb'),
        as_attachment=as_attachment,
        filename=sr.product.invoice_filename,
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
            updated_provider = form.save(commit=False)
            updated_provider.product_categories = ', '.join(
                form.cleaned_data['product_categories']
            )
            updated_provider.save()
            _sync_brand_authorisations(updated_provider)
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
        action = request.POST.get('action', 'provider_decision')
        provider_id = request.POST.get('provider_id')
        provider = get_object_or_404(ServiceProvider, pk=provider_id)

        if action == 'brand_decision':
            if provider.provider_type != 'authorised':
                messages.error(
                    request,
                    'Independent providers cannot receive brand authorisation.',
                )
            else:
                brand_auth_id = request.POST.get('brand_auth_id')
                brand_decision = request.POST.get('brand_decision')
                brand_auth = get_object_or_404(
                    BrandAuthorisation, pk=brand_auth_id, provider=provider
                )
                if brand_decision in {'approved', 'rejected', 'pending'}:
                    brand_auth.status = brand_decision
                    brand_auth.save(update_fields=['status', 'updated_at'])
                    messages.success(
                        request,
                        f'{provider.business_name} authorisation for {brand_auth.brand} marked as {brand_auth.get_status_display()}.',
                    )
            return redirect(f"{request.path}?selected={provider.pk}")

        decision = request.POST.get('decision')
        if decision in {'verified', 'rejected', 'pending'}:
            provider.verification_status = decision
            provider.save(update_fields=['verification_status', 'updated_at'])
            if decision == 'verified' and provider.provider_type == 'authorised':
                _sync_brand_authorisations(provider)
                provider.brand_authorisations.filter(status='pending').update(status='approved')
            messages.success(
                request,
                f'{provider.business_name} marked as {provider.get_verification_status_display()}.',
            )
        return redirect('services:admin_provider_list')

    providers = list(
        ServiceProvider.objects.select_related('user')
        .prefetch_related('brand_authorisations')
        .all()
    )
    pending_providers = [p for p in providers if p.verification_status == 'pending']
    selected_id = request.GET.get('selected', '').strip()
    selected_provider = None
    if selected_id.isdigit():
        selected_provider = next((p for p in providers if p.pk == int(selected_id)), None)
    if selected_provider is None:
        selected_provider = pending_providers[0] if pending_providers else (providers[0] if providers else None)
    if selected_provider is not None:
        _sync_brand_authorisations(selected_provider)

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


def _prepare_conversations(queryset, current_user, search_query, is_provider):
    """Attach last_message and unread_count to each conversation and apply search."""
    q_lower = search_query.lower()
    items = []
    for conv in queryset:
        if q_lower:
            if is_provider:
                cust_name = (
                    conv.customer.customer_profile.full_name
                    if hasattr(conv.customer, 'customer_profile')
                    else ''
                )
                target_text = f'{cust_name} {conv.customer.email} {conv.customer.username}'.lower()
            else:
                target_text = f'{conv.provider.business_name} {conv.provider.city}'.lower()
            if q_lower not in target_text:
                continue

        msgs = list(conv.messages.all())
        conv.last_message = msgs[-1] if msgs else None
        conv.unread_count = sum(
            1 for m in msgs if not m.is_read and m.sender_id != current_user.id
        )
        items.append(conv)
    return items


@login_required
def customer_messages(request, pk=None):
    base_qs = (
        Conversation.objects.filter(customer=request.user)
        .select_related('provider')
        .prefetch_related('messages')
    )
    q = request.GET.get('q', '').strip()
    conversations = _prepare_conversations(base_qs, request.user, q, is_provider=False)

    active_conv = None
    if pk is not None:
        active_conv = get_object_or_404(
            Conversation.objects.select_related('provider'),
            pk=pk,
            customer=request.user,
        )
    elif conversations:
        active_conv = conversations[0]

    form = MessageForm()
    if active_conv is not None:
        # Mark incoming messages from the provider as read
        active_conv.messages.filter(is_read=False).exclude(sender=request.user).update(is_read=True)
        # Keep sidebar badge count accurate for active conversation
        for c in conversations:
            if c.pk == active_conv.pk:
                c.unread_count = 0

        if request.method == 'POST':
            form = MessageForm(request.POST)
            if form.is_valid():
                Message.objects.create(
                    conversation=active_conv,
                    sender=request.user,
                    body=form.cleaned_data['body'],
                )
                active_conv.save(update_fields=['updated_at'])
                return redirect('services:customer_messages_detail', pk=active_conv.pk)
            messages.error(request, 'Please type a message before sending.')

    chat_messages = (
        active_conv.messages.select_related('sender').all() if active_conv else []
    )
    return render(
        request,
        'customer/messages.html',
        {
            'conversations': conversations,
            'active_conv': active_conv,
            'chat_messages': chat_messages,
            'form': form,
            'search_query': q,
            'active_menu': 'messages',
        },
    )


@login_required
def customer_start_conversation(request, provider_id):
    provider = get_object_or_404(
        ServiceProvider,
        pk=provider_id,
        verification_status='verified',
    )
    conv, _ = Conversation.objects.get_or_create(
        customer=request.user,
        provider=provider,
    )
    return redirect('services:customer_messages_detail', pk=conv.pk)


@login_required
def provider_messages(request, pk=None):
    provider = getattr(request.user, 'provider_profile', None)
    if provider is None:
        messages.error(request, 'This page is restricted to Service Provider accounts.')
        return redirect('accounts:dashboard')

    base_qs = (
        Conversation.objects.filter(provider=provider)
        .select_related('customer', 'customer__customer_profile')
        .prefetch_related('messages')
    )
    q = request.GET.get('q', '').strip()
    conversations = _prepare_conversations(base_qs, request.user, q, is_provider=True)

    active_conv = None
    if pk is not None:
        active_conv = get_object_or_404(
            Conversation.objects.select_related('customer', 'customer__customer_profile'),
            pk=pk,
            provider=provider,
        )
    elif conversations:
        active_conv = conversations[0]

    form = MessageForm()
    if active_conv is not None:
        active_conv.messages.filter(is_read=False).exclude(sender=request.user).update(is_read=True)
        for c in conversations:
            if c.pk == active_conv.pk:
                c.unread_count = 0

        if request.method == 'POST':
            form = MessageForm(request.POST)
            if form.is_valid():
                Message.objects.create(
                    conversation=active_conv,
                    sender=request.user,
                    body=form.cleaned_data['body'],
                )
                active_conv.save(update_fields=['updated_at'])
                return redirect('services:provider_messages_detail', pk=active_conv.pk)
            messages.error(request, 'Please type a message before sending.')

    chat_messages = (
        active_conv.messages.select_related('sender').all() if active_conv else []
    )
    return render(
        request,
        'provider/messages.html',
        {
            'provider': provider,
            'conversations': conversations,
            'active_conv': active_conv,
            'chat_messages': chat_messages,
            'form': form,
            'search_query': q,
            'active_menu': 'messages',
        },
    )


@login_required
def provider_start_conversation(request, customer_id):
    provider = getattr(request.user, 'provider_profile', None)
    if provider is None:
        messages.error(request, 'This page is restricted to Service Provider accounts.')
        return redirect('accounts:dashboard')

    customer = get_object_or_404(User, pk=customer_id)
    has_relationship = (
        ServiceRequest.objects.filter(provider=provider, customer=customer).exists()
        or WarrantyClaim.objects.filter(provider=provider, customer=customer).exists()
        or Conversation.objects.filter(provider=provider, customer=customer).exists()
    )
    if not has_relationship:
        raise Http404('No service request or claim found for this customer.')

    conv, _ = Conversation.objects.get_or_create(
        customer=customer,
        provider=provider,
    )
    return redirect('services:provider_messages_detail', pk=conv.pk)
