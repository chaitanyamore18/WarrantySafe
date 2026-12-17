import re

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.models import User


PHONE_ALLOWED_RE = re.compile(r'^[+\d\s().-]+$')


class CustomerRegistrationForm(forms.Form):
    """Validates customer sign-up input per SRS and Figma registration design."""

    full_name = forms.CharField(
        max_length=150,
        required=True,
        error_messages={'required': 'Full name is required.'},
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
    address = forms.CharField(
        max_length=300,
        required=False,
    )

    def clean_full_name(self):
        value = self.cleaned_data.get('full_name', '').strip()
        if not value:
            raise forms.ValidationError('Full name is required.')
        if len(value) < 2:
            raise forms.ValidationError('Full name must be at least 2 characters.')
        return value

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
            raise forms.ValidationError(
                'Phone number may contain only digits, spaces, +, -, and parentheses.'
            )
        digits = re.sub(r'\D', '', phone)
        if len(digits) < 10 or len(digits) > 15:
            raise forms.ValidationError('Phone number must contain between 10 and 15 digits.')
        return phone

    def clean_password(self):
        password = self.cleaned_data.get('password', '')
        if not password or not password.strip():
            raise forms.ValidationError('Password is required.')
        if len(password) < 8:
            raise forms.ValidationError('Password must be at least 8 characters long.')
        return password

    def clean_address(self):
        return self.cleaned_data.get('address', '').strip()

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        raw_password = self.data.get('password', '')
        confirm_password = cleaned_data.get('confirm_password')
        effective_password = password if password is not None else raw_password
        if effective_password and confirm_password and effective_password != confirm_password:
            self.add_error('confirm_password', 'Passwords do not match.')
        return cleaned_data


class CustomerLoginForm(forms.Form):
    """Validates customer login credentials against Django authentication."""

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
    remember_me = forms.BooleanField(required=False)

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
            matched_user = User.objects.filter(email__iexact=email).first()
            username_to_auth = matched_user.username if matched_user else email
            user = authenticate(self.request, username=username_to_auth, password=password)
            if user is None:
                raise forms.ValidationError(
                    'Invalid email address or password. Please check your credentials and try again.'
                )
            if not user.is_active:
                raise forms.ValidationError('This account is inactive.')
            self.user_cache = user

        return cleaned_data

    def get_user(self):
        return self.user_cache


class CustomerProfileForm(forms.Form):
    """Validates customer profile updates (FR-08, FR-09)."""

    full_name = forms.CharField(
        max_length=150,
        required=True,
        error_messages={'required': 'Full name is required.'},
    )
    phone = forms.CharField(
        max_length=20,
        required=True,
        error_messages={'required': 'Phone number is required.'},
    )
    address = forms.CharField(
        max_length=300,
        required=False,
    )

    def clean_full_name(self):
        value = self.cleaned_data.get('full_name', '').strip()
        if not value:
            raise forms.ValidationError('Full name is required.')
        if len(value) < 2:
            raise forms.ValidationError('Full name must be at least 2 characters.')
        return value

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '').strip()
        if not phone:
            raise forms.ValidationError('Phone number is required.')
        if not PHONE_ALLOWED_RE.match(phone):
            raise forms.ValidationError(
                'Phone number may contain only digits, spaces, +, -, and parentheses.'
            )
        digits = re.sub(r'\D', '', phone)
        if len(digits) < 10 or len(digits) > 15:
            raise forms.ValidationError('Phone number must contain between 10 and 15 digits.')
        return phone

    def clean_address(self):
        return self.cleaned_data.get('address', '').strip()
