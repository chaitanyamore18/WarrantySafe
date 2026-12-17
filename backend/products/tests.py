import io
import shutil
import tempfile
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .models import Product, add_months


def _create_test_image_bytes(fmt='PNG'):
    buffer = io.BytesIO()
    img = Image.new('RGB', (40, 40), color=(13, 124, 114))
    img.save(buffer, format=fmt)
    return buffer.getvalue()


class ProductTests(TestCase):
    def setUp(self):
        self.temp_media = tempfile.mkdtemp()
        self.user = User.objects.create_user(
            username='alex@example.com',
            email='alex@example.com',
            password='Password123',
        )
        self.other_user = User.objects.create_user(
            username='other@example.com',
            email='other@example.com',
            password='Password123',
        )
        self.client.force_login(self.user)
        self.list_url = reverse('products:list')
        self.create_url = reverse('products:create')

    def tearDown(self):
        shutil.rmtree(self.temp_media, ignore_errors=True)

    def test_add_months_handles_month_end(self):
        self.assertEqual(add_months(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(add_months(date(2026, 3, 15), 12), date(2027, 3, 15))

    def test_create_product_with_image_and_invoice_auto_calculates_expiry(self):
        with override_settings(MEDIA_ROOT=self.temp_media):
            purchase_date = timezone.localdate() - timedelta(days=10)
            image_file = SimpleUploadedFile(
                'laptop.png',
                _create_test_image_bytes('PNG'),
                content_type='image/png',
            )
            invoice_file = SimpleUploadedFile(
                'asus_invoice.pdf',
                b'%PDF-1.4 sample invoice bytes',
                content_type='application/pdf',
            )

            res = self.client.post(
                self.create_url,
                {
                    'name': '  ASUS TUF Gaming Laptop  ',
                    'brand': 'ASUS',
                    'category': 'Laptop & Computer',
                    'model_number': '  FX507ZC4  ',
                    'purchase_date': purchase_date.isoformat(),
                    'warranty_start_date': purchase_date.isoformat(),
                    'warranty_duration_months': '12',
                    'product_image': image_file,
                    'invoice_file': invoice_file,
                },
                follow=True,
            )

            product = Product.objects.get(owner=self.user)
            self.assertRedirects(res, reverse('products:detail', args=[product.pk]))
            self.assertEqual(product.name, 'ASUS TUF Gaming Laptop')
            self.assertEqual(product.model_number, 'FX507ZC4')
            self.assertEqual(product.warranty_expiry_date, add_months(purchase_date, 12))
            self.assertContains(res, 'ASUS TUF Gaming Laptop')
            self.assertContains(res, 'FX507ZC4')
            self.assertContains(res, 'asus_invoice.pdf')

            list_res = self.client.get(self.list_url)
            self.assertContains(list_res, 'ASUS TUF Gaming Laptop')

            dash_res = self.client.get(reverse('accounts:dashboard'))
            self.assertContains(dash_res, 'ASUS TUF Gaming Laptop')

    def test_validation_rejects_future_purchase_date_invalid_files_and_preserves_input(self):
        future_date = timezone.localdate() + timedelta(days=5)
        bad_image = SimpleUploadedFile('animation.gif', _create_test_image_bytes('GIF'), content_type='image/gif')
        bad_invoice = SimpleUploadedFile('script.txt', b'plain text', content_type='text/plain')

        res = self.client.post(
            self.create_url,
            {
                'name': 'Galaxy S24',
                'brand': 'Samsung',
                'category': 'Mobile & Tablet',
                'model_number': 'SM-S921B',
                'purchase_date': future_date.isoformat(),
                'warranty_start_date': (future_date - timedelta(days=10)).isoformat(),
                'warranty_duration_months': '0',
                'product_image': bad_image,
                'invoice_file': bad_invoice,
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Purchase date cannot be in the future.')
        self.assertContains(res, 'Warranty duration must be a positive number of months.')
        self.assertContains(res, 'Product image must be a JPG, PNG, or WEBP file.')
        self.assertContains(res, 'Invoice must be a PDF, JPG, PNG, or WEBP file.')
        self.assertContains(res, 'value="Galaxy S24"')
        self.assertContains(res, 'value="SM-S921B"')
        self.assertEqual(Product.objects.count(), 0)

    def test_ownership_isolation_blocks_other_users(self):
        product = Product.objects.create(
            owner=self.user,
            name='Private Device',
            brand='Apple',
            category='Mobile & Tablet',
            model_number='A3101',
            purchase_date=date(2026, 1, 10),
            warranty_start_date=date(2026, 1, 10),
            warranty_duration_months=12,
            warranty_expiry_date=date(2027, 1, 10),
        )

        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(reverse('products:detail', args=[product.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('products:invoice', args=[product.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('products:delete', args=[product.pk])).status_code, 404)
        self.assertNotContains(self.client.get(self.list_url), 'Private Device')

    def test_warranty_tracking_and_invoice_upload(self):
        with override_settings(MEDIA_ROOT=self.temp_media):
            product = Product.objects.create(
                owner=self.user,
                name='LG Smart TV',
                brand='LG',
                category='TV & Entertainment',
                model_number='OLED55C3',
                purchase_date=timezone.localdate() - timedelta(days=30),
                warranty_start_date=timezone.localdate() - timedelta(days=30),
                warranty_duration_months=12,
                warranty_expiry_date=timezone.localdate() + timedelta(days=335),
            )
            other_product = Product.objects.create(
                owner=self.other_user,
                name='Other User Fridge',
                brand='Whirlpool',
                category='Home Appliances',
                model_number='WRF555',
                purchase_date=date(2026, 1, 5),
                warranty_start_date=date(2026, 1, 5),
                warranty_duration_months=12,
                warranty_expiry_date=date(2027, 1, 5),
            )

            track_res = self.client.get(reverse('products:warranty_tracking'))
            self.assertEqual(track_res.status_code, 200)
            self.assertContains(track_res, 'LG Smart TV')
            self.assertNotContains(track_res, 'Other User Fridge')

            invoices_url = reverse('products:invoices')
            bad_upload = self.client.post(
                invoices_url,
                {
                    'product': str(other_product.pk),
                    'invoice_file': SimpleUploadedFile('bad.txt', b'abc', content_type='text/plain'),
                },
            )
            self.assertEqual(bad_upload.status_code, 200)
            self.assertContains(bad_upload, 'Invoice must be a PDF, JPG, PNG, or WEBP file.')

            good_upload = self.client.post(
                invoices_url,
                {
                    'product': str(product.pk),
                    'invoice_file': SimpleUploadedFile('lg_tv_invoice.pdf', b'%PDF-1.4 data', content_type='application/pdf'),
                },
                follow=True,
            )
            self.assertRedirects(good_upload, invoices_url)
            self.assertContains(good_upload, 'lg_tv_invoice.pdf')
            self.assertContains(good_upload, 'LG Smart TV')

    def test_edit_product_and_ownership_protection(self):
        product = Product.objects.create(
            owner=self.user,
            name='Old TV',
            brand='LG',
            category='TV & Entertainment',
            model_number='OLED48',
            purchase_date=date(2026, 2, 1),
            warranty_start_date=date(2026, 2, 1),
            warranty_duration_months=12,
            warranty_expiry_date=date(2027, 2, 1),
        )
        edit_url = reverse('products:edit', args=[product.pk])
        res = self.client.post(
            edit_url,
            {
                'name': 'Updated LG OLED TV',
                'brand': 'LG',
                'category': 'TV & Entertainment',
                'model_number': 'OLED55',
                'purchase_date': '2026-02-01',
                'warranty_start_date': '2026-02-01',
                'warranty_duration_months': '24',
            },
            follow=True,
        )
        self.assertRedirects(res, reverse('products:detail', args=[product.pk]))
        product.refresh_from_db()
        self.assertEqual(product.name, 'Updated LG OLED TV')
        self.assertEqual(product.warranty_duration_months, 24)
        self.assertEqual(product.warranty_expiry_date, date(2028, 2, 1))

        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(edit_url).status_code, 404)
