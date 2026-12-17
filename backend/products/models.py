import calendar
from datetime import date
from pathlib import Path

from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


def add_months(source_date: date, months: int) -> date:
    """Add calendar months to a date, clamping day to the target month's length."""
    total_months = source_date.month - 1 + months
    year = source_date.year + total_months // 12
    month = total_months % 12 + 1
    day = min(source_date.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


class Product(models.Model):
    """Stores a customer's registered product, warranty terms, image, and invoice."""

    CATEGORY_CHOICES = [
        ('Laptop & Computer', 'Laptop & Computer'),
        ('Mobile & Tablet', 'Mobile & Tablet'),
        ('TV & Entertainment', 'TV & Entertainment'),
        ('Home Appliances', 'Home Appliances'),
        ('Kitchen Appliances', 'Kitchen Appliances'),
        ('Audio & Wearables', 'Audio & Wearables'),
        ('Camera & Accessories', 'Camera & Accessories'),
        ('Other', 'Other'),
    ]

    BRAND_CHOICES = [
        ('ASUS', 'ASUS'),
        ('Apple', 'Apple'),
        ('Samsung', 'Samsung'),
        ('LG', 'LG'),
        ('Whirlpool', 'Whirlpool'),
        ('Sony', 'Sony'),
        ('Dell', 'Dell'),
        ('HP', 'HP'),
        ('Lenovo', 'Lenovo'),
        ('Bosch', 'Bosch'),
        ('Other', 'Other'),
    ]

    DURATION_CHOICES = [
        (6, '6 months'),
        (12, '12 months'),
        (18, '18 months'),
        (24, '24 months'),
        (36, '36 months'),
        (48, '48 months'),
        (60, '60 months'),
    ]

    owner = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='products',
    )
    name = models.CharField(max_length=150)
    brand = models.CharField(max_length=100)
    category = models.CharField(max_length=100, choices=CATEGORY_CHOICES)
    model_number = models.CharField(max_length=100)
    purchase_date = models.DateField()
    warranty_start_date = models.DateField()
    warranty_duration_months = models.PositiveIntegerField()
    warranty_expiry_date = models.DateField()
    product_image = models.ImageField(
        upload_to='products/images/',
        blank=True,
        null=True,
    )
    invoice_file = models.FileField(
        upload_to='products/invoices/',
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.name} ({self.brand} - {self.model_number})'

    @property
    def days_remaining(self) -> int:
        return (self.warranty_expiry_date - timezone.localdate()).days

    @property
    def warranty_status(self) -> str:
        days = self.days_remaining
        if days < 0:
            return 'expired'
        if days <= 90:
            return 'expiring_soon'
        return 'active'

    @property
    def warranty_status_label(self) -> str:
        labels = {
            'active': 'Active',
            'expiring_soon': 'Expiring Soon',
            'expired': 'Expired',
        }
        return labels[self.warranty_status]

    @property
    def invoice_filename(self) -> str:
        if not self.invoice_file:
            return ''
        return Path(self.invoice_file.name).name

    @property
    def invoice_size_display(self) -> str:
        if not self.invoice_file:
            return ''
        try:
            size_bytes = self.invoice_file.size
        except OSError:
            return ''
        if size_bytes >= 1024 * 1024:
            return f'{size_bytes / (1024 * 1024):.1f} MB'
        return f'{max(1, round(size_bytes / 1024))} KB'
