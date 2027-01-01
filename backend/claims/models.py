from pathlib import Path

from django.contrib.auth.models import User
from django.db import models

from products.models import Product
from services.models import ServiceProvider


class WarrantyClaim(models.Model):
    """Customer warranty claim submitted for a registered product."""

    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('under_review', 'Under Review'),
        ('approved', 'Approved'),
        ('completed', 'Completed'),
        ('rejected', 'Rejected'),
    ]

    customer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='warranty_claims',
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='warranty_claims',
    )
    provider = models.ForeignKey(
        ServiceProvider,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='warranty_claims',
    )
    issue_reason = models.CharField(max_length=150)
    claim_description = models.TextField()
    supporting_document = models.FileField(
        upload_to='claims/documents/',
        blank=True,
        null=True,
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='pending',
    )
    admin_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.claim_code} - {self.product.name}'

    @property
    def claim_code(self):
        year = self.created_at.year if self.created_at else 2026
        return f'CLM-{year}-{self.pk:04d}' if self.pk else 'CLM-NEW'

    @property
    def document_filename(self):
        if not self.supporting_document:
            return ''
        return Path(self.supporting_document.name).name
