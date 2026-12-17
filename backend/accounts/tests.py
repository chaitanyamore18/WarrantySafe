from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import CustomerProfile


class CustomerAuthTests(TestCase):
    def setUp(self):
        self.register_url = reverse('accounts:register')
        self.login_url = reverse('accounts:login')
        self.dashboard_url = reverse('accounts:dashboard')
        self.logout_url = reverse('accounts:logout')

    def test_pages_render_and_link_to_each_other(self):
        login_res = self.client.get(self.login_url)
        self.assertEqual(login_res.status_code, 200)
        self.assertContains(login_res, f'href="{self.register_url}"')

        reg_res = self.client.get(self.register_url)
        self.assertEqual(reg_res.status_code, 200)
        self.assertContains(reg_res, f'href="{self.login_url}"')

    def test_registration_success_creates_user_and_profile(self):
        res = self.client.post(
            self.register_url,
            {
                'full_name': '  Alex Morgan  ',
                'email': '  Alex.Morgan@Example.COM  ',
                'phone': '+91 98765 43210',
                'password': 'SecurePass123',
                'confirm_password': 'SecurePass123',
                'address': '  123 MG Road, Pune  ',
            },
            follow=True,
        )
        self.assertRedirects(res, self.login_url)
        self.assertContains(res, 'Your WarrantySafe customer account has been created')

        user = User.objects.get(email='alex.morgan@example.com')
        self.assertTrue(user.check_password('SecurePass123'))
        profile = CustomerProfile.objects.get(user=user)
        self.assertEqual(profile.full_name, 'Alex Morgan')
        self.assertEqual(profile.phone, '+91 98765 43210')
        self.assertEqual(profile.address, '123 MG Road, Pune')

    def test_registration_validation_errors_preserve_input(self):
        res = self.client.post(
            self.register_url,
            {
                'full_name': '   ',
                'email': 'not-an-email',
                'phone': '123',
                'password': 'short',
                'confirm_password': 'different',
                'address': '221B Baker Street',
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Full name is required.')
        self.assertContains(res, 'Please enter a valid email address.')
        self.assertContains(res, 'Phone number must contain between 10 and 15 digits.')
        self.assertContains(res, 'Password must be at least 8 characters long.')
        self.assertContains(res, 'Passwords do not match.')
        self.assertContains(res, 'value="not-an-email"')
        self.assertContains(res, 'value="221B Baker Street"')

    def test_registration_rejects_password_mismatch(self):
        res = self.client.post(
            self.register_url,
            {
                'full_name': 'Alex Morgan',
                'email': 'alex.mismatch@example.com',
                'phone': '9876543210',
                'password': 'SecurePass123',
                'confirm_password': 'OtherPass123',
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Passwords do not match.')

    def test_registration_rejects_duplicate_email_case_insensitive(self):
        User.objects.create_user(
            username='alex@example.com',
            email='alex@example.com',
            password='Password123',
        )
        res = self.client.post(
            self.register_url,
            {
                'full_name': 'Alex Two',
                'email': 'ALEX@example.com',
                'phone': '9876543210',
                'password': 'Password123',
                'confirm_password': 'Password123',
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'An account with this email address already exists.')

    def test_login_success_redirects_to_dashboard_and_protects_dashboard(self):
        unauth = self.client.get(self.dashboard_url)
        self.assertEqual(unauth.status_code, 302)
        self.assertIn(self.login_url, unauth.url)

        user = User.objects.create_user(
            username='jane@example.com',
            email='jane@example.com',
            password='Password123',
        )
        CustomerProfile.objects.create(
            user=user,
            full_name='Jane Doe',
            phone='9876543210',
        )

        res = self.client.post(
            self.login_url,
            {
                'email': '  JANE@example.com ',
                'password': 'Password123',
                'remember_me': 'on',
            },
            follow=True,
        )
        self.assertRedirects(res, self.dashboard_url)
        self.assertContains(res, 'Welcome back, Jane!')
        self.assertContains(res, 'Jane Doe')

    def test_login_invalid_credentials_and_email_format(self):
        bad_email = self.client.post(
            self.login_url,
            {'email': 'bad-email', 'password': 'Password123'},
        )
        self.assertEqual(bad_email.status_code, 200)
        self.assertContains(bad_email, 'Please enter a valid email address.')

        bad_creds = self.client.post(
            self.login_url,
            {'email': 'nobody@example.com', 'password': 'WrongPassword'},
        )
        self.assertEqual(bad_creds.status_code, 200)
        self.assertContains(bad_creds, 'Invalid email address or password.')
        self.assertContains(bad_creds, 'value="nobody@example.com"')

    def test_logout_redirects_to_login(self):
        user = User.objects.create_user(
            username='sam@example.com',
            email='sam@example.com',
            password='Password123',
        )
        self.client.force_login(user)
        res = self.client.post(self.logout_url, follow=True)
        self.assertRedirects(res, self.login_url)
        self.assertContains(res, 'You have been signed out safely.')

    def test_customer_profile_view_and_update(self):
        user = User.objects.create_user(
            username='prof@example.com',
            email='prof@example.com',
            password='Password123',
        )
        CustomerProfile.objects.create(
            user=user,
            full_name='Old Name',
            phone='9876543210',
            address='Old Address',
        )
        self.client.force_login(user)
        profile_url = reverse('accounts:profile')
        res = self.client.post(
            profile_url,
            {
                'full_name': '  New Name  ',
                'phone': '+91 98765 11111',
                'address': '  New Street, Pune  ',
            },
            follow=True,
        )
        self.assertRedirects(res, profile_url)
        self.assertContains(res, 'Your profile has been updated.')
        profile = CustomerProfile.objects.get(user=user)
        self.assertEqual(profile.full_name, 'New Name')
        self.assertEqual(profile.phone, '+91 98765 11111')
        self.assertEqual(profile.address, 'New Street, Pune')
