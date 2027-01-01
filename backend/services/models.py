from pathlib import Path

from django.contrib.auth.models import User
from django.db import models

from products.models import Product


class ServiceProvider(models.Model):
    """Service provider business profile and platform verification status."""

    VERIFICATION_CHOICES = [
        ('pending', 'Pending'),
        ('verified', 'Verified'),
        ('rejected', 'Rejected'),
    ]

    PROVIDER_TYPE_CHOICES = [
        ('authorised', 'Manufacturer-Authorised Service Provider'),
        ('independent', 'Independent Service Provider'),
    ]

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='provider_profile',
    )
    provider_type = models.CharField(
        max_length=20,
        choices=PROVIDER_TYPE_CHOICES,
        default='independent',
    )
    contact_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)
    business_name = models.CharField(max_length=180)
    city = models.CharField(max_length=100, blank=True)
    address = models.TextField()
    services_summary = models.TextField()
    product_categories = models.CharField(max_length=400, blank=True)
    supported_brands = models.CharField(max_length=250)
    verification_document = models.FileField(
        upload_to='providers/documents/',
        blank=True,
        null=True,
    )
    verification_status = models.CharField(
        max_length=20,
        choices=VERIFICATION_CHOICES,
        default='pending',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.business_name} ({self.get_verification_status_display()})'

    @property
    def brand_list(self):
        return [b.strip() for b in self.supported_brands.split(',') if b.strip()]

    @property
    def category_list(self):
        return [c.strip() for c in self.product_categories.split(',') if c.strip()]

    @property
    def is_authorised_provider(self):
        return self.provider_type == 'authorised'

    @property
    def approved_brands_list(self):
        if not self.is_authorised_provider or self.verification_status != 'verified':
            return []
        return list(
            self.brand_authorisations.filter(status='approved').values_list('brand', flat=True)
        )

    def is_authorised_for_brand(self, brand_name):
        if not brand_name or not self.is_authorised_provider or self.verification_status != 'verified':
            return False
        return self.brand_authorisations.filter(
            brand__iexact=brand_name.strip(),
            status='approved',
        ).exists()

    @property
    def initials(self):
        parts = [p[0].upper() for p in self.business_name.split() if p]
        return ''.join(parts[:2]) or 'SP'

    @property
    def verification_document_filename(self):
        if not self.verification_document:
            return ''
        return Path(self.verification_document.name).name

    @property
    def verification_document_size_display(self):
        if not self.verification_document:
            return ''
        try:
            size_bytes = self.verification_document.size
        except OSError:
            return ''
        if size_bytes >= 1024 * 1024:
            return f'{size_bytes / (1024 * 1024):.1f} MB'
        return f'{max(1, round(size_bytes / 1024))} KB'


class BrandAuthorisation(models.Model):
    """Per-brand authorisation status verified by Admin for authorised providers."""

    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ]

    provider = models.ForeignKey(
        ServiceProvider,
        on_delete=models.CASCADE,
        related_name='brand_authorisations',
    )
    brand = models.CharField(max_length=100)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='pending',
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('provider', 'brand')
        ordering = ['brand']

    def __str__(self):
        return f'{self.provider.business_name} - {self.brand} ({self.get_status_display()})'


class ProviderService(models.Model):
    """Individual service offering maintained by a service provider."""

    provider = models.ForeignKey(
        ServiceProvider,
        on_delete=models.CASCADE,
        related_name='offered_services',
    )
    service_name = models.CharField(max_length=150)
    category = models.CharField(max_length=100, choices=Product.CATEGORY_CHOICES)
    supported_brand = models.CharField(max_length=100)
    description = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.service_name} - {self.provider.business_name}'


class ServiceRequest(models.Model):
    """Customer repair or service request assigned to a verified service provider."""

    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('accepted', 'Accepted'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('rejected', 'Rejected'),
    ]
    REPAIR_TYPE_CHOICES = [
        ('general', 'General Repair'),
        ('warranty', 'Manufacturer Warranty Repair'),
    ]

    customer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='service_requests',
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='service_requests',
    )
    provider = models.ForeignKey(
        ServiceProvider,
        on_delete=models.CASCADE,
        related_name='incoming_requests',
    )
    warranty_claim = models.ForeignKey(
        'claims.WarrantyClaim',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='service_requests',
    )
    repair_type = models.CharField(
        max_length=20,
        choices=REPAIR_TYPE_CHOICES,
        default='general',
    )
    issue_description = models.TextField()
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='pending',
    )
    provider_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.reference_code} - {self.product.name}'

    @property
    def reference_code(self):
        year = self.created_at.year if self.created_at else 2026
        return f'SR-{year}-{self.pk:04d}' if self.pk else 'SR-NEW'


class Conversation(models.Model):
    """One-to-one chat thread between a Customer and a Service Provider."""

    customer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='conversations',
    )
    provider = models.ForeignKey(
        ServiceProvider,
        on_delete=models.CASCADE,
        related_name='conversations',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('customer', 'provider')
        ordering = ['-updated_at']

    def __str__(self):
        return f'{self.customer.email or self.customer.username} <-> {self.provider.business_name}'


class Message(models.Model):
    """Individual text message inside a Conversation."""

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name='messages',
    )
    sender = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='sent_messages',
    )
    body = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'Message from {self.sender.email or self.sender.username}'
