from pathlib import Path

from django import forms

from products.forms import ALLOWED_INVOICE_EXTENSIONS, MAX_INVOICE_BYTES
from products.models import Product

from .models import WarrantyClaim


class WarrantyClaimForm(forms.ModelForm):
    """Validates customer warranty claim submissions."""

    product = forms.ModelChoiceField(
        queryset=Product.objects.none(),
        required=True,
        error_messages={'required': 'Please select a registered product.'},
    )

    class Meta:
        model = WarrantyClaim
        fields = ['product', 'issue_reason', 'claim_description', 'supporting_document']
        error_messages = {
            'issue_reason': {'required': 'Issue / reason is required.'},
            'claim_description': {'required': 'Claim description is required.'},
        }

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['product'].queryset = Product.objects.filter(owner=user).order_by('name')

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


class AdminClaimUpdateForm(forms.Form):
    """Validates administrator status updates and remarks on warranty claims."""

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
