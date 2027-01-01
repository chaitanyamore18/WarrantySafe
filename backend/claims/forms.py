from pathlib import Path

from django import forms

from products.forms import ALLOWED_INVOICE_EXTENSIONS, MAX_INVOICE_BYTES
from products.models import Product
from services.models import ServiceProvider

from .models import WarrantyClaim


class WarrantyClaimForm(forms.ModelForm):
    """Validates customer warranty claim submissions to an authorised provider."""

    product = forms.ModelChoiceField(
        queryset=Product.objects.none(),
        required=True,
        error_messages={'required': 'Please select a registered product.'},
    )
    provider = forms.ModelChoiceField(
        queryset=ServiceProvider.objects.none(),
        required=True,
        error_messages={'required': 'Please select an authorised service provider.'},
    )

    class Meta:
        model = WarrantyClaim
        fields = ['product', 'provider', 'issue_reason', 'claim_description', 'supporting_document']
        error_messages = {
            'issue_reason': {'required': 'Issue / reason is required.'},
            'claim_description': {'required': 'Claim description is required.'},
        }

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['product'].queryset = Product.objects.filter(owner=user).order_by('name')
        self.fields['provider'].queryset = ServiceProvider.objects.filter(
            verification_status='verified',
            provider_type='authorised',
        ).prefetch_related('brand_authorisations', 'offered_services').order_by('business_name')

    def clean_issue_reason(self):
        val = self.cleaned_data.get('issue_reason', '').strip()
        if not val:
            raise forms.ValidationError('Issue / reason is required.')
        if len(val) < 3:
            raise forms.ValidationError('Issue / reason must be at least 3 characters.')
        return val

    def clean_claim_description(self):
        val = self.cleaned_data.get('claim_description', '').strip()
        if not val:
            raise forms.ValidationError('Claim description is required.')
        if len(val) < 10:
            raise forms.ValidationError('Claim description must be at least 10 characters.')
        return val

    def clean_supporting_document(self):
        doc = self.cleaned_data.get('supporting_document')
        if not doc:
            return doc
        ext = Path(doc.name).suffix.lower()
        if ext not in ALLOWED_INVOICE_EXTENSIONS:
            raise forms.ValidationError(
                'Supporting document must be a PDF, JPG, PNG, or WEBP file.'
            )
        if doc.size > MAX_INVOICE_BYTES:
            raise forms.ValidationError('Supporting document must be 10 MB or smaller.')
        return doc

    def clean(self):
        cleaned_data = super().clean()
        product = cleaned_data.get('product')
        provider = cleaned_data.get('provider')
        if product and provider:
            if not provider.is_authorised_for_brand(product.brand):
                self.add_error(
                    'provider',
                    f'{provider.business_name} is not authorised for {product.brand} warranty claims.',
                )
            else:
                supports_category = (
                    product.category in provider.category_list
                    or provider.offered_services.filter(category__iexact=product.category).exists()
                )
                if not supports_category:
                    self.add_error(
                        'provider',
                        f'{provider.business_name} does not cover the {product.category} category.',
                    )
        return cleaned_data


class ProviderClaimUpdateForm(forms.Form):
    """Validates authorised provider review decisions and remarks on warranty claims."""

    status = forms.ChoiceField(
        choices=[
            ('pending', 'Pending'),
            ('under_review', 'Under Review'),
            ('approved', 'Approved'),
            ('rejected', 'Rejected'),
        ],
        required=True,
    )
    admin_notes = forms.CharField(
        required=False,
        max_length=1000,
        widget=forms.Textarea,
    )

    def clean_admin_notes(self):
        return self.cleaned_data.get('admin_notes', '').strip()
