from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import InvoiceUploadForm, ProductForm
from .models import Product


def _build_product_stats(products_qs):
    products = list(products_qs)
    total_count = len(products)
    active_count = sum(1 for p in products if p.warranty_status == 'active')
    expiring_soon_count = sum(1 for p in products if p.warranty_status == 'expiring_soon')
    expired_count = sum(1 for p in products if p.warranty_status == 'expired')
    return products, {
        'total': total_count,
        'active': active_count,
        'expiring_soon': expiring_soon_count,
        'expired': expired_count,
    }


@login_required
def product_list(request):
    base_qs = Product.objects.filter(owner=request.user)
    _, stats = _build_product_stats(base_qs)

    q = request.GET.get('q', '').strip()
    brand = request.GET.get('brand', '').strip()
    category = request.GET.get('category', '').strip()
    status_filter = request.GET.get('status', '').strip()
    sort = request.GET.get('sort', 'recent').strip()

    filtered_qs = base_qs
    if q:
        filtered_qs = filtered_qs.filter(
            Q(name__icontains=q) | Q(brand__icontains=q) | Q(model_number__icontains=q)
        )
    if brand:
        filtered_qs = filtered_qs.filter(brand__iexact=brand)
    if category:
        filtered_qs = filtered_qs.filter(category__iexact=category)

    if sort == 'name':
        filtered_qs = filtered_qs.order_by('name')
    elif sort == 'expiry':
        filtered_qs = filtered_qs.order_by('warranty_expiry_date')
    else:
        filtered_qs = filtered_qs.order_by('-created_at')

    products = list(filtered_qs)
    if status_filter in {'active', 'expiring_soon', 'expired'}:
        products = [p for p in products if p.warranty_status == status_filter]

    brands = (
        base_qs.order_by('brand')
        .values_list('brand', flat=True)
        .distinct()
    )
    categories = (
        base_qs.order_by('category')
        .values_list('category', flat=True)
        .distinct()
    )

    context = {
        'products': products,
        'stats': stats,
        'brands': brands,
        'categories': categories,
        'filters': {
            'q': q,
            'brand': brand,
            'category': category,
            'status': status_filter,
            'sort': sort,
        },
        'active_menu': 'products',
    }
    return render(request, 'customer/products_list.html', context)


@login_required
def product_create(request):
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            product = form.save(commit=False)
            product.owner = request.user
            product.save()
            messages.success(
                request,
                f'"{product.name}" has been registered with your warranty details.',
            )
            return redirect('products:detail', pk=product.pk)
        messages.error(request, 'Please correct the highlighted errors below.')
    else:
        form = ProductForm(initial={'warranty_duration_months': 12})

    return render(
        request,
        'customer/product_form.html',
        {
            'form': form,
            'duration_choices': Product.DURATION_CHOICES,
            'active_menu': 'products',
        },
    )


@login_required
def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk, owner=request.user)
    days = product.days_remaining
    return render(
        request,
        'customer/product_detail.html',
        {
            'product': product,
            'abs_days_remaining': abs(days),
            'active_menu': 'products',
        },
    )


@login_required
def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk, owner=request.user)
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            form.save()
            messages.success(request, f'"{product.name}" has been updated.')
            return redirect('products:detail', pk=product.pk)
        messages.error(request, 'Please correct the highlighted errors below.')
    else:
        form = ProductForm(instance=product)

    return render(
        request,
        'customer/product_form.html',
        {
            'form': form,
            'product': product,
            'is_edit': True,
            'duration_choices': Product.DURATION_CHOICES,
            'active_menu': 'products',
        },
    )


@login_required
def product_invoice_download(request, pk):
    product = get_object_or_404(Product, pk=pk, owner=request.user)
    if not product.invoice_file:
        raise Http404('No invoice document uploaded for this product.')
    as_attachment = request.GET.get('download') == '1'
    return FileResponse(
        product.invoice_file.open('rb'),
        as_attachment=as_attachment,
        filename=product.invoice_filename,
    )


@login_required
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk, owner=request.user)
    if request.method == 'POST':
        name = product.name
        product.delete()
        messages.success(request, f'"{name}" has been removed from your products.')
        return redirect('products:list')
    return redirect('products:detail', pk=product.pk)


@login_required
def warranty_tracking(request):
    base_qs = Product.objects.filter(owner=request.user).order_by('warranty_expiry_date')
    all_products, stats = _build_product_stats(base_qs)

    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()

    products = all_products
    if q:
        q_lower = q.lower()
        products = [
            p
            for p in products
            if q_lower in p.name.lower()
            or q_lower in p.brand.lower()
            or q_lower in p.model_number.lower()
        ]
    if status_filter in {'active', 'expiring_soon', 'expired'}:
        products = [p for p in products if p.warranty_status == status_filter]

    return render(
        request,
        'customer/warranty_tracking.html',
        {
            'products': products,
            'stats': stats,
            'filters': {'q': q, 'status': status_filter},
            'active_menu': 'warranty',
        },
    )


@login_required
def invoice_list(request):
    user_products = Product.objects.filter(owner=request.user)

    if request.method == 'POST':
        upload_form = InvoiceUploadForm(request.user, request.POST, request.FILES)
        if upload_form.is_valid():
            product = upload_form.cleaned_data['product']
            product.invoice_file = upload_form.cleaned_data['invoice_file']
            product.save(update_fields=['invoice_file', 'updated_at'])
            messages.success(
                request,
                f'Invoice uploaded for "{product.name}".',
            )
            return redirect('products:invoices')
        messages.error(request, 'Unable to upload invoice. Please check the errors below.')
    else:
        upload_form = InvoiceUploadForm(request.user)

    q = request.GET.get('q', '').strip()
    products_with_invoices = list(
        user_products.exclude(invoice_file='').exclude(invoice_file__isnull=True).order_by('-updated_at')
    )

    current_year = timezone.localdate().year
    uploaded_this_year = sum(1 for p in products_with_invoices if p.updated_at.year == current_year)
    latest_upload_date = products_with_invoices[0].updated_at if products_with_invoices else None

    total_bytes = 0
    for p in products_with_invoices:
        try:
            total_bytes += p.invoice_file.size
        except OSError:
            pass

    if total_bytes >= 1024 * 1024:
        storage_used = f'{total_bytes / (1024 * 1024):.1f} MB'
    elif total_bytes > 0:
        storage_used = f'{max(1, round(total_bytes / 1024))} KB'
    else:
        storage_used = '0 KB'

    filtered_invoices = products_with_invoices
    if q:
        q_lower = q.lower()
        filtered_invoices = [
            p
            for p in products_with_invoices
            if q_lower in p.invoice_filename.lower()
            or q_lower in p.name.lower()
            or q_lower in p.brand.lower()
        ]

    return render(
        request,
        'customer/invoices.html',
        {
            'invoices': filtered_invoices,
            'total_documents': len(products_with_invoices),
            'total_products_count': user_products.count(),
            'uploaded_this_year': uploaded_this_year,
            'latest_upload_date': latest_upload_date,
            'storage_used': storage_used,
            'search_query': q,
            'upload_form': upload_form,
            'has_products': user_products.exists(),
            'active_menu': 'invoices',
        },
    )
