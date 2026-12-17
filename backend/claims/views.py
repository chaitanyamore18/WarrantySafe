from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from products.models import Product
from services.models import ServiceProvider

from .forms import AdminClaimUpdateForm, WarrantyClaimForm
from .models import WarrantyClaim


def _is_staff_user(user):
    return user.is_authenticated and user.is_staff


@login_required
def claim_list(request):
    base_qs = WarrantyClaim.objects.filter(customer=request.user).select_related('product')
    all_claims = list(base_qs)

    stats = {
        'total': len(all_claims),
        'open': sum(1 for c in all_claims if c.status in {'pending', 'under_review'}),
        'approved': sum(1 for c in all_claims if c.status == 'approved'),
        'completed': sum(1 for c in all_claims if c.status == 'completed'),
    }

    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    product_filter = request.GET.get('product', '').strip()

    claims = all_claims
    if q:
        q_lower = q.lower()
        claims = [
            c
            for c in claims
            if q_lower in c.claim_code.lower()
            or q_lower in c.product.name.lower()
            or q_lower in c.issue_reason.lower()
        ]
    if status_filter in {'pending', 'under_review', 'approved', 'completed', 'rejected'}:
        claims = [c for c in claims if c.status == status_filter]
    if product_filter.isdigit():
        pid = int(product_filter)
        claims = [c for c in claims if c.product_id == pid]

    user_products = Product.objects.filter(owner=request.user).order_by('name')

    return render(
        request,
        'customer/claims_list.html',
        {
            'claims': claims,
            'stats': stats,
            'user_products': user_products,
            'filters': {
                'q': q,
                'status': status_filter,
                'product': product_filter,
            },
            'active_menu': 'claims',
        },
    )


@login_required
def claim_create(request):
    initial = {}
    product_id = request.GET.get('product', '').strip()
    if product_id.isdigit():
        initial['product'] = product_id

    if request.method == 'POST':
        form = WarrantyClaimForm(request.user, request.POST, request.FILES)
        if form.is_valid():
            claim = form.save(commit=False)
            claim.customer = request.user
            claim.save()
            messages.success(
                request,
                f'Warranty claim {claim.claim_code} submitted successfully.',
            )
            return redirect('claims:detail', pk=claim.pk)
        messages.error(request, 'Please correct the highlighted errors below.')
    else:
        form = WarrantyClaimForm(request.user, initial=initial)

    return render(
        request,
        'customer/claim_form.html',
        {
            'form': form,
            'has_products': Product.objects.filter(owner=request.user).exists(),
            'active_menu': 'claims',
        },
    )


@login_required
def claim_detail(request, pk):
    claim = get_object_or_404(
        WarrantyClaim.objects.select_related('product'),
        pk=pk,
        customer=request.user,
    )
    return render(
        request,
        'customer/claim_detail.html',
        {
            'claim': claim,
            'active_menu': 'claims',
        },
    )


@login_required
def claim_document(request, pk):
    claim = get_object_or_404(WarrantyClaim, pk=pk, customer=request.user)
    if not claim.supporting_document:
        raise Http404('No supporting document uploaded.')
    as_attachment = request.GET.get('download') == '1'
    return FileResponse(
        claim.supporting_document.open('rb'),
        as_attachment=as_attachment,
        filename=claim.document_filename,
    )


@user_passes_test(_is_staff_user, login_url='services:admin_login')
def admin_claim_list(request):
    all_claims = list(
        WarrantyClaim.objects.select_related(
            'product',
            'customer',
            'customer__customer_profile',
        ).all()
    )
    stats = {
        'total': len(all_claims),
        'pending': sum(1 for c in all_claims if c.status == 'pending'),
        'under_review': sum(1 for c in all_claims if c.status == 'under_review'),
        'approved': sum(1 for c in all_claims if c.status == 'approved'),
        'rejected': sum(1 for c in all_claims if c.status == 'rejected'),
    }

    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()

    claims = all_claims
    if q:
        q_lower = q.lower()
        claims = [
            c
            for c in claims
            if q_lower in c.claim_code.lower()
            or q_lower in c.product.name.lower()
            or q_lower in c.product.brand.lower()
            or q_lower in (c.customer.email or '').lower()
            or q_lower in (
                c.customer.customer_profile.full_name.lower()
                if hasattr(c.customer, 'customer_profile')
                else ''
            )
        ]
    if status_filter in {'pending', 'under_review', 'approved', 'rejected', 'completed'}:
        claims = [c for c in claims if c.status == status_filter]

    pending_badge_count = ServiceProvider.objects.filter(verification_status='pending').count()
    return render(
        request,
        'admin/claims_list.html',
        {
            'claims': claims,
            'stats': stats,
            'filters': {'q': q, 'status': status_filter},
            'pending_badge_count': pending_badge_count,
            'active_menu': 'claims',
        },
    )


@user_passes_test(_is_staff_user, login_url='services:admin_login')
def admin_claim_detail(request, pk):
    claim = get_object_or_404(
        WarrantyClaim.objects.select_related(
            'product',
            'customer',
            'customer__customer_profile',
        ),
        pk=pk,
    )

    if request.method == 'POST':
        form = AdminClaimUpdateForm(request.POST)
        if form.is_valid():
            claim.status = form.cleaned_data['status']
            claim.admin_notes = form.cleaned_data['admin_notes']
            claim.save(update_fields=['status', 'admin_notes', 'updated_at'])
            messages.success(
                request,
                f'Claim {claim.claim_code} updated to {claim.get_status_display()}.',
            )
            return redirect('claims:admin_detail', pk=claim.pk)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = AdminClaimUpdateForm(
            initial={
                'status': claim.status if claim.status != 'completed' else 'approved',
                'admin_notes': claim.admin_notes,
            }
        )

    pending_badge_count = ServiceProvider.objects.filter(verification_status='pending').count()
    return render(
        request,
        'admin/claim_detail.html',
        {
            'claim': claim,
            'form': form,
            'pending_badge_count': pending_badge_count,
            'active_menu': 'claims',
        },
    )


@user_passes_test(_is_staff_user, login_url='services:admin_login')
def admin_claim_document(request, pk):
    claim = get_object_or_404(WarrantyClaim, pk=pk)
    if not claim.supporting_document:
        raise Http404('No supporting document uploaded.')
    as_attachment = request.GET.get('download') == '1'
    return FileResponse(
        claim.supporting_document.open('rb'),
        as_attachment=as_attachment,
        filename=claim.document_filename,
    )


@user_passes_test(_is_staff_user, login_url='services:admin_login')
def admin_claim_invoice(request, pk):
    claim = get_object_or_404(WarrantyClaim.objects.select_related('product'), pk=pk)
    if not claim.product.invoice_file:
        raise Http404('No purchase invoice uploaded for this product.')
    as_attachment = request.GET.get('download') == '1'
    return FileResponse(
        claim.product.invoice_file.open('rb'),
        as_attachment=as_attachment,
        filename=claim.product.invoice_filename,
    )
