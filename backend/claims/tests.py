import shutil
import tempfile
from datetime import date

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from products.models import Product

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
                    'issue_reason': 'Display flickering',
                    'claim_description': 'Screen flickers intermittently after 20 minutes of use.',
                    'supporting_document': doc,
                },
                follow=True,
            )
            claim = WarrantyClaim.objects.get(customer=self.user)
            self.assertRedirects(res, reverse('claims:detail', args=[claim.pk]))
            self.assertContains(res, 'Display flickering')

            self.client.force_login(self.other)
            self.assertEqual(self.client.get(reverse('claims:detail', args=[claim.pk])).status_code, 404)
            self.assertEqual(self.client.get(reverse('claims:document', args=[claim.pk])).status_code, 404)

    def test_claim_validation_rejects_short_description_and_bad_file(self):
        bad_doc = SimpleUploadedFile('notes.txt', b'hello', content_type='text/plain')
        res = self.client.post(
            reverse('claims:create'),
            {
                'product': str(self.product.pk),
                'issue_reason': 'ab',
                'claim_description': 'short',
                'supporting_document': bad_doc,
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Issue / reason must be at least 3 characters.')
        self.assertContains(res, 'Claim description must be at least 10 characters.')
        self.assertContains(res, 'Supporting document must be a PDF, JPG, PNG, or WEBP file.')

    def test_admin_claim_review_and_customer_remarks_visibility(self):
        staff = User.objects.create_user(
            username='staff@example.com',
            email='staff@example.com',
            password='Password123',
            is_staff=True,
        )
        claim = WarrantyClaim.objects.create(
            customer=self.user,
            product=self.product,
            issue_reason='Speaker distortion',
            claim_description='Audio crackles at medium volume during calls.',
        )

        # Non-staff blocked from admin claim review
        self.assertEqual(self.client.get(reverse('claims:admin_list')).status_code, 302)

        # Staff reviews and approves with remarks
        self.client.force_login(staff)
        admin_detail_url = reverse('claims:admin_detail', args=[claim.pk])
        res = self.client.post(
            admin_detail_url,
            {
                'status': 'approved',
                'admin_notes': 'Verified invoice and warranty coverage. Approved.',
            },
            follow=True,
        )
        self.assertRedirects(res, admin_detail_url)
        claim.refresh_from_db()
        self.assertEqual(claim.status, 'approved')

        # Customer sees remarks and Proceed to Service Request button
        self.client.force_login(self.user)
        cust_res = self.client.get(reverse('claims:detail', args=[claim.pk]))
        self.assertContains(cust_res, 'Verified invoice and warranty coverage. Approved.')
        self.assertContains(cust_res, 'Proceed to Service Request')
