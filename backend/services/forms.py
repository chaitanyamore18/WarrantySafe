import re
from pathlib import Path

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.models import User

from products.forms import ALLOWED_INVOICE_EXTENSIONS, MAX_INVOICE_BYTES
from products.models import Product

from .models import ProviderService, ServiceProvider, ServiceRequest


PHONE_ALLOWED_RE = re.compile(r'^[+\d\s().-]+$')


class ServiceRequestForm(forms.Form):
    """Validates a customer's service request submission."""

    product = forms.ModelChoiceField(
        queryset=Product.objects.none(),
        required=True,
        error_messages={'required': 'Please select one of your registered products.'},
    )
    provider = forms.ModelChoiceField(
        queryset=ServiceProvider.objects.none(),
        required=True,
        error_messages={'required': 'Please select a verified service provider.'},
    )
    issue_description = forms.CharField(
        required=True,
        widget=forms.Textarea,
        error_messages={'required': 'Please describe the issue or repair needed.'},
    )

    def __init__(self, user, *args, eligible_providers=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['product'].queryset = Product.objects.filter(owner=user).order_by('name')
        if eligible_providers is not None:
            self.fields['provider'].queryset = eligible_providers.order_by('business_name')
        else:
            self.fields['provider'].queryset = ServiceProvider.objects.filter(
                verification_status='verified'
            ).order_by('business_name')

    def clean_issue_description(self):
        desc = self.cleaned_data.get('issue_description', '').strip()
        if not desc:
            raise forms.ValidationError('Please describe the issue or repair needed.')
        if len(desc) < 10:
            raise forms.ValidationError('Issue description must be at least 10 characters.')
        return desc


class ProviderRegistrationForm(forms.Form):
    """Validates service provider registration per SRS."""

    provider_type = forms.ChoiceField(
        choices=ServiceProvider.PROVIDER_TYPE_CHOICES,
        required=True,
        error_messages={'required': 'Please select a provider type.'},
    )
    contact_name = forms.CharField(
        max_length=150,
        required=True,
        error_messages={'required': 'Contact name is required.'},
    )
    email = forms.EmailField(
        max_length=254,
        required=True,
        error_messages={
            'required': 'Email address is required.',
            'invalid': 'Please enter a valid email address.',
        },
    )
    phone = forms.CharField(
        max_length=20,
        required=True,
        error_messages={'required': 'Phone number is required.'},
    )
    business_name = forms.CharField(
        max_length=180,
        required=True,
        error_messages={'required': 'Business name is required.'},
    )
    city = forms.CharField(
        max_length=100,
        required=True,
        error_messages={'required': 'City / location is required.'},
    )
    address = forms.CharField(
        max_length=400,
        required=True,
        error_messages={'required': 'Business address is required.'},
    )
    services_summary = forms.CharField(
        max_length=400,
        required=True,
        error_messages={'required': 'Services offered is required.'},
    )
    product_categories = forms.MultipleChoiceField(
        choices=Product.CATEGORY_CHOICES,
        required=True,
        widget=forms.CheckboxSelectMultiple,
        error_messages={'required': 'Select at least one product category.'},
    )
    supported_brands = forms.CharField(
        max_length=250,
        required=True,
        error_messages={'required': 'Supported brands is required.'},
    )
    verification_document = forms.FileField(
        required=True,
        error_messages={'required': 'Please upload a business verification document.'},
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput,
        error_messages={'required': 'Password is required.'},
    )
    confirm_password = forms.CharField(
        required=True,
        widget=forms.PasswordInput,
        error_messages={'required': 'Please confirm your password.'},
    )

    def _clean_non_empty(self, field, label):
        val = self.cleaned_data.get(field, '').strip()
        if not val:
            raise forms.ValidationError(f'{label} is required.')
        return val

    def clean_contact_name(self):
        return self._clean_non_empty('contact_name', 'Contact name')

    def clean_business_name(self):
        return self._clean_non_empty('business_name', 'Business name')

    def clean_city(self):
        return self._clean_non_empty('city', 'City')

    def clean_address(self):
        return self._clean_non_empty('address', 'Business address')

    def clean_services_summary(self):
        return self._clean_non_empty('services_summary', 'Services offered')

    def clean_supported_brands(self):
        raw = self._clean_non_empty('supported_brands', 'Supported brands')
        brands = [b.strip() for b in raw.split(',') if b.strip()]
        if not brands:
            raise forms.ValidationError('Enter at least one supported brand.')
        return ', '.join(brands)

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exists() or User.objects.filter(username__iexact=email).exists():
            raise forms.ValidationError('An account with this email address already exists.')
        return email

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '').strip()
        if not phone:
            raise forms.ValidationError('Phone number is required.')
        if not PHONE_ALLOWED_RE.match(phone):
            raise forms.ValidationError('Phone number contains invalid characters.')
        digits = re.sub(r'\D', '', phone)
        if len(digits) < 10 or len(digits) > 15:
            raise forms.ValidationError('Phone number must contain between 10 and 15 digits.')
        return phone

    def clean_password(self):
        password = self.cleaned_data.get('password', '')
        if len(password) < 8:
            raise forms.ValidationError('Password must be at least 8 characters long.')
        return password

    def clean_verification_document(self):
        doc = self.cleaned_data.get('verification_document')
        if not doc:
            return doc
        ext = Path(doc.name).suffix.lower()
        if ext not in ALLOWED_INVOICE_EXTENSIONS:
            raise forms.ValidationError(
                'Verification document must be a PDF, JPG, PNG, or WEBP file.'
            )
        if doc.size > MAX_INVOICE_BYTES:
            raise forms.ValidationError('Verification document must be 10 MB or smaller.')
        return doc

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password') or self.data.get('password', '')
        confirm_password = cleaned_data.get('confirm_password')
        if password and confirm_password and password != confirm_password:
            self.add_error('confirm_password', 'Passwords do not match.')
        return cleaned_data


class ProviderLoginForm(forms.Form):
    """Authenticates a registered Service Provider."""

    email = forms.EmailField(
        max_length=254,
        required=True,
        error_messages={
            'required': 'Email address is required.',
            'invalid': 'Please enter a valid email address.',
        },
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput,
        error_messages={'required': 'Password is required.'},
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean_email(self):
        return self.cleaned_data.get('email', '').strip().lower()

    def clean(self):
        cleaned_data = super().clean()
        email = cleaned_data.get('email')
        password = cleaned_data.get('password')
        if email and password:
            matched = User.objects.filter(email__iexact=email).first()
            username = matched.username if matched else email
            user = authenticate(self.request, username=username, password=password)
            if user is None or not hasattr(user, 'provider_profile'):
                raise forms.ValidationError(
                    'Invalid service provider credentials.'
                )
            self.user_cache = user
        return cleaned_data

    def get_user(self):
        return self.user_cache


class ProviderServiceForm(forms.ModelForm):
    """Validates a service offering added by a provider."""

    class Meta:
        model = ProviderService
        fields = ['service_name', 'category', 'supported_brand', 'description']
        error_messages = {
            'service_name': {'required': 'Service name is required.'},
            'category': {'required': 'Category is required.'},
            'supported_brand': {'required': 'Supported brand is required.'},
            'description': {'required': 'Service description is required.'},
        }

    def clean_service_name(self):
        val = self.cleaned_data.get('service_name', '').strip()
        if not val:
            raise forms.ValidationError('Service name is required.')
        return val

    def clean_supported_brand(self):
        val = self.cleaned_data.get('supported_brand', '').strip()
        if not val:
            raise forms.ValidationError('Supported brand is required.')
        return val

    def clean_description(self):
        val = self.cleaned_data.get('description', '').strip()
        if not val:
            raise forms.ValidationError('Service description is required.')
        return val


class ServiceRequestStatusForm(forms.Form):
    """Validates provider status updates on incoming service requests."""

    status = forms.ChoiceField(
        choices=[
            ('accepted', 'Accepted'),
            ('in_progress', 'In Progress'),
            ('completed', 'Completed'),
            ('rejected', 'Rejected'),
        ],
        required=True,
    )
    provider_notes = forms.CharField(required=False, max_length=500)

    def clean_provider_notes(self):
        return self.cleaned_data.get('provider_notes', '').strip()


class ProviderProfileForm(forms.ModelForm):
    """Validates updates to a service provider's business profile."""

    product_categories = forms.MultipleChoiceField(
        choices=Product.CATEGORY_CHOICES,
        required=True,
        widget=forms.CheckboxSelectMultiple,
        error_messages={'required': 'Select at least one product category.'},
    )

    class Meta:
        model = ServiceProvider
        fields = [
            'provider_type',
            'contact_name',
            'phone',
            'business_name',
            'city',
            'address',
            'services_summary',
            'supported_brands',
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and not self.is_bound:
            self.initial['product_categories'] = self.instance.category_list

    def _clean_non_empty(self, field, label):
        val = self.cleaned_data.get(field, '').strip()
        if not val:
            raise forms.ValidationError(f'{label} is required.')
        return val

    def clean_contact_name(self):
        return self._clean_non_empty('contact_name', 'Contact name')

    def clean_business_name(self):
        return self._clean_non_empty('business_name', 'Business name')

    def clean_city(self):
        return self._clean_non_empty('city', 'City')

    def clean_address(self):
        return self._clean_non_empty('address', 'Business address')

    def clean_services_summary(self):
        return self._clean_non_empty('services_summary', 'Services offered')

    def clean_supported_brands(self):
        raw = self._clean_non_empty('supported_brands', 'Supported brands')
        brands = [b.strip() for b in raw.split(',') if b.strip()]
        if not brands:
            raise forms.ValidationError('Enter at least one supported brand.')
        return ', '.join(brands)

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '').strip()
        if not phone:
            raise forms.ValidationError('Phone number is required.')
        if not PHONE_ALLOWED_RE.match(phone):
            raise forms.ValidationError('Phone number contains invalid characters.')
        digits = re.sub(r'\D', '', phone)
        if len(digits) < 10 or len(digits) > 15:
            raise forms.ValidationError('Phone number must contain between 10 and 15 digits.')
        return phone


class AdminLoginForm(forms.Form):
    """Authenticates a platform administrator (is_staff)."""

    email = forms.CharField(
        max_length=254,
        required=True,
        error_messages={'required': 'Email or username is required.'},
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput,
        error_messages={'required': 'Password is required.'},
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean_email(self):
        return self.cleaned_data.get('email', '').strip().lower()

    def clean(self):
        cleaned_data = super().clean()
        identifier = cleaned_data.get('email')
        password = cleaned_data.get('password')
        if identifier and password:
            matched = User.objects.filter(email__iexact=identifier).first()
            username = matched.username if matched else identifier
            user = authenticate(self.request, username=username, password=password)
            if user is None or not user.is_staff:
                raise forms.ValidationError('Invalid administrator credentials.')
            self.user_cache = user
        return cleaned_data

    def get_user(self):
        return self.user_cache


class MessageForm(forms.Form):
    """Validates a chat message before saving."""

    body = forms.CharField(
        max_length=1000,
        required=True,
        error_messages={'required': 'Please type a message before sending.'},
    )

    def clean_body(self):
        text = self.cleaned_data.get('body', '').strip()
        if not text:
            raise forms.ValidationError('Message cannot be empty.')
        return text
