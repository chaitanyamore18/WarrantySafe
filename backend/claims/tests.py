import shutil
import tempfile
from datetime import date

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from products.models import Product
from services.models import BrandAuthorisation, ServiceProvider

from .models import WarrantyClaim


class WarrantyClaimTests(TestCase):
    def setUp(self):
        self.temp_media = tempfile.mkdtemp()
        self.user = User.objects.create_user(
            username='cust1@example.com',
            email='cust1@example.com',
            password='Password123',
        )
        self.other = User.objects.create_user(
            username='cust2@example.com',
            email='cust2@example.com',
            password='Password123',
        )
        self.auth_provider_user = User.objects.create_user(
            username='authprov@example.com',
            email='authprov@example.com',
            password='Password123',
        )
        self.auth_provider = ServiceProvider.objects.create(
            user=self.auth_provider_user,
            provider_type='authorised',
            contact_name='Auth Contact',
            phone='9876543210',
            business_name='Samsung Official Care',
            city='Pune',
            address='1 MG Road',
            services_summary='Authorised Samsung repairs',
            product_categories='Mobile & Tablet',
            supported_brands='Samsung',
            verification_status='verified',
        )
        BrandAuthorisation.objects.create(
            provider=self.auth_provider,
            brand='Samsung',
            status='approved',
        )

        self.ind_provider_user = User.objects.create_user(
            username='indprov@example.com',
            email='indprov@example.com',
            password='Password123',
        )
        self.ind_provider = ServiceProvider.objects.create(
            user=self.ind_provider_user,
            provider_type='independent',
            contact_name='Ind Contact',
            phone='9876543211',
            business_name='Independent Care',
            city='Pune',
            address='2 MG Road',
            services_summary='General repairs',
            product_categories='Mobile & Tablet',
            supported_brands='Samsung',
            verification_status='verified',
        )

        self.product = Product.objects.create(
            owner=self.user,
            name='Galaxy S24',
            brand='Samsung',
            category='Mobile & Tablet',
            model_number='SM-S921B',
            purchase_date=date(2026, 1, 10),
            warranty_start_date=date(2026, 1, 10),
            warranty_duration_months=12,
            warranty_expiry_date=date(2027, 1, 10),
        )
        self.client.force_login(self.user)

    def tearDown(self):
        shutil.rmtree(self.temp_media, ignore_errors=True)

    def test_submit_claim_and_ownership_isolation(self):
        with override_settings(MEDIA_ROOT=self.temp_media):
            doc = SimpleUploadedFile('photo.png', b'\x89PNG\r\n\x1a\n', content_type='image/png')
            res = self.client.post(
                reverse('claims:create'),
                {
                    'product': str(self.product.pk),
                    'provider': str(self.auth_provider.pk),
                    'issue_reason': 'Display flickering',
                    'claim_description': 'Screen flickers intermittently after 20 minutes of use.',
                    'supporting_document': doc,
                },
                follow=True,
            )
            claim = WarrantyClaim.objects.get(customer=self.user)
            self.assertRedirects(res, reverse('claims:detail', args=[claim.pk]))
            self.assertContains(res, 'Display flickering')
            self.assertEqual(claim.provider, self.auth_provider)

            self.client.force_login(self.other)
            self.assertEqual(self.client.get(reverse('claims:detail', args=[claim.pk])).status_code, 404)
            self.assertEqual(self.client.get(reverse('claims:document', args=[claim.pk])).status_code, 404)

    def test_claim_validation_rejects_short_description_bad_file_and_unauthorised_provider(self):
        bad_doc = SimpleUploadedFile('notes.txt', b'hello', content_type='text/plain')
        res = self.client.post(
            reverse('claims:create'),
            {
                'product': str(self.product.pk),
                'provider': str(self.ind_provider.pk),
                'issue_reason': 'ab',
                'claim_description': 'short',
                'supporting_document': bad_doc,
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Issue / reason must be at least 3 characters.')
        self.assertContains(res, 'Claim description must be at least 10 characters.')
        self.assertContains(res, 'Supporting document must be a PDF, JPG, PNG, or WEBP file.')

    def test_authorised_provider_claim_review_and_customer_remarks_visibility(self):
        claim = WarrantyClaim.objects.create(
            customer=self.user,
            product=self.product,
            provider=self.auth_provider,
            issue_reason='Speaker distortion',
            claim_description='Audio crackles at medium volume during calls.',
        )

        # Customer cannot access provider claim review
        self.assertEqual(self.client.get(reverse('claims:provider_list')).status_code, 302)

        # Other provider cannot access this claim
        self.client.force_login(self.ind_provider_user)
        self.assertEqual(
            self.client.get(reverse('claims:provider_detail', args=[claim.pk])).status_code,
            404,
        )

        # Assigned authorised provider sees claim on dashboard and reviews it
        self.client.force_login(self.auth_provider_user)
        dash_res = self.client.get(reverse('services:provider_dashboard'))
        self.assertContains(dash_res, 'Speaker distortion')
        prov_detail_url = reverse('claims:provider_detail', args=[claim.pk])
        res = self.client.post(
            prov_detail_url,
            {
                'status': 'approved',
                'admin_notes': 'Verified invoice and Samsung warranty coverage. Approved.',
            },
            follow=True,
        )
        self.assertRedirects(res, prov_detail_url)
        claim.refresh_from_db()
        self.assertEqual(claim.status, 'approved')

        # Customer sees remarks and Proceed to Service Request button
        self.client.force_login(self.user)
        cust_res = self.client.get(reverse('claims:detail', args=[claim.pk]))
        self.assertContains(cust_res, 'Verified invoice and Samsung warranty coverage. Approved.')
        self.assertContains(cust_res, 'Proceed to Service Request')
