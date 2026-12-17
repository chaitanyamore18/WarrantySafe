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

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='provider_profile',
    )
    contact_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)
    business_name = models.CharField(max_length=180)
    city = models.CharField(max_length=100, blank=True)
    address = models.TextField()
    services_summary = models.TextField()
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
