from pathlib import Path

from django import forms
from django.utils import timezone

from .models import Product, add_months


ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
ALLOWED_INVOICE_EXTENSIONS = {'.pdf', '.jpg', '.jpeg', '.png', '.webp'}
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_INVOICE_BYTES = 10 * 1024 * 1024


class ProductForm(forms.ModelForm):
    """Validates product registration, warranty dates, and uploaded files."""

    brand = forms.CharField(
        max_length=100,
        required=True,
        error_messages={'required': 'Brand is required.'},
    )
    category = forms.ChoiceField(
        choices=Product.CATEGORY_CHOICES,
        required=True,
        error_messages={'required': 'Product category is required.'},
    )
    warranty_duration_months = forms.IntegerField(
        min_value=1,
        max_value=240,
        required=True,
        error_messages={
            'required': 'Warranty duration is required.',
            'min_value': 'Warranty duration must be a positive number of months.',
            'max_value': 'Warranty duration cannot exceed 240 months.',
            'invalid': 'Please enter a valid number of months.',
        },
    )
    warranty_expiry_date = forms.DateField(required=False)

    class Meta:
        model = Product
        fields = [
            'name',
            'brand',
            'category',
            'model_number',
            'purchase_date',
            'warranty_start_date',
            'warranty_duration_months',
            'warranty_expiry_date',
            'product_image',
            'invoice_file',
        ]
        error_messages = {
            'name': {'required': 'Product name is required.'},
            'model_number': {'required': 'Model number is required.'},
            'purchase_date': {
                'required': 'Purchase date is required.',
                'invalid': 'Please enter a valid purchase date.',
            },
            'warranty_start_date': {
                'required': 'Warranty start date is required.',
                'invalid': 'Please enter a valid warranty start date.',
            },
        }

    def clean_name(self):
        value = self.cleaned_data.get('name', '').strip()
        if not value:
            raise forms.ValidationError('Product name is required.')
        return value

    def clean_brand(self):
        value = self.cleaned_data.get('brand', '').strip()
        if not value:
            raise forms.ValidationError('Brand is required.')
        return value

    def clean_model_number(self):
        value = self.cleaned_data.get('model_number', '').strip()
        if not value:
            raise forms.ValidationError('Model number is required.')
        return value

    def clean_purchase_date(self):
        purchase_date = self.cleaned_data.get('purchase_date')
        if purchase_date and purchase_date > timezone.localdate():
            raise forms.ValidationError('Purchase date cannot be in the future.')
        return purchase_date

    def clean_product_image(self):
        image = self.cleaned_data.get('product_image')
        if not image:
            return image
        ext = Path(image.name).suffix.lower()
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            raise forms.ValidationError('Product image must be a JPG, PNG, or WEBP file.')
        if image.size > MAX_IMAGE_BYTES:
            raise forms.ValidationError('Product image must be 5 MB or smaller.')
        return image

    def clean_invoice_file(self):
        invoice = self.cleaned_data.get('invoice_file')
        if not invoice:
            return invoice
        ext = Path(invoice.name).suffix.lower()
        if ext not in ALLOWED_INVOICE_EXTENSIONS:
            raise forms.ValidationError(
                'Invoice must be a PDF, JPG, PNG, or WEBP file.'
            )
        if invoice.size > MAX_INVOICE_BYTES:
            raise forms.ValidationError('Invoice document must be 10 MB or smaller.')
        return invoice

    def clean(self):
        cleaned_data = super().clean()
        purchase_date = cleaned_data.get('purchase_date')
        start_date = cleaned_data.get('warranty_start_date')
        duration = cleaned_data.get('warranty_duration_months')
        expiry_date = cleaned_data.get('warranty_expiry_date')

        if purchase_date and start_date and start_date < purchase_date:
            self.add_error(
                'warranty_start_date',
                'Warranty start date cannot be earlier than the purchase date.',
            )

        if start_date and duration:
            calculated_expiry = add_months(start_date, duration)
            if not expiry_date:
                cleaned_data['warranty_expiry_date'] = calculated_expiry
            elif expiry_date <= start_date:
                self.add_error(
                    'warranty_expiry_date',
                    'Warranty expiry date must be after the warranty start date.',
                )

        return cleaned_data


class InvoiceUploadForm(forms.Form):
    """Validates uploading or replacing an invoice for a customer's product."""

    product = forms.ModelChoiceField(
        queryset=Product.objects.none(),
        required=True,
        error_messages={'required': 'Please select a registered product.'},
    )
    invoice_file = forms.FileField(
        required=True,
        error_messages={'required': 'Please choose an invoice file to upload.'},
    )

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['product'].queryset = Product.objects.filter(owner=user).order_by('name')

    def clean_invoice_file(self):
        invoice = self.cleaned_data.get('invoice_file')
        if not invoice:
            return invoice
        ext = Path(invoice.name).suffix.lower()
        if ext not in ALLOWED_INVOICE_EXTENSIONS:
            raise forms.ValidationError(
                'Invoice must be a PDF, JPG, PNG, or WEBP file.'
            )
        if invoice.size > MAX_INVOICE_BYTES:
            raise forms.ValidationError('Invoice document must be 10 MB or smaller.')
        return invoice
