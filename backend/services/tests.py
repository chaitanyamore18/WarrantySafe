import shutil
import tempfile
from datetime import date

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from products.models import Product
from accounts.models import CustomerProfile

from .models import ServiceProvider, ServiceRequest


class ServicesWorkflowTests(TestCase):
    def setUp(self):
        self.temp_media = tempfile.mkdtemp()
        self.customer = User.objects.create_user(
            username='c@example.com',
            email='c@example.com',
            password='Password123',
        )
        self.staff = User.objects.create_user(
            username='admin@example.com',
            email='admin@example.com',
            password='Password123',
            is_staff=True,
        )
        self.product = Product.objects.create(
            owner=self.customer,
            name='ASUS Laptop',
            brand='ASUS',
            category='Laptop & Computer',
            model_number='FX507',
            purchase_date=date(2026, 3, 15),
            warranty_start_date=date(2026, 3, 15),
            warranty_duration_months=12,
            warranty_expiry_date=date(2027, 3, 15),
        )

    def tearDown(self):
        shutil.rmtree(self.temp_media, ignore_errors=True)

    def test_provider_registration_admin_verification_and_service_request_flow(self):
        with override_settings(MEDIA_ROOT=self.temp_media):
            # 0. Reject invalid document type
            bad_reg = self.client.post(
                reverse('services:provider_register'),
                {
                    'provider_type': 'authorised',
                    'contact_name': 'Ravi Kumar',
                    'email': 'bad@example.com',
                    'phone': '9876543210',
                    'business_name': 'BadDoc Services',
                    'city': 'Pune',
                    'address': '12 FC Road, Pune',
                    'services_summary': 'Diagnostics',
                    'product_categories': ['Laptop & Computer'],
                    'supported_brands': 'ASUS',
                    'verification_document': SimpleUploadedFile('doc.txt', b'abc', content_type='text/plain'),
                    'password': 'Password123',
                    'confirm_password': 'Password123',
                },
            )
            self.assertEqual(bad_reg.status_code, 200)
            self.assertContains(bad_reg, 'Verification document must be a PDF, JPG, PNG, or WEBP file.')

            # 1. Provider registers with valid PDF verification document
            reg_res = self.client.post(
                reverse('services:provider_register'),
                {
                    'provider_type': 'authorised',
                    'contact_name': 'Ravi Kumar',
                    'email': 'techcare@example.com',
                    'phone': '9876543210',
                    'business_name': 'TechCare Solutions',
                    'city': 'Pune',
                    'address': '12 FC Road, Pune',
                    'services_summary': 'Diagnostics and laptop repair',
                    'product_categories': ['Laptop & Computer', 'Mobile & Tablet'],
                    'supported_brands': 'ASUS, Dell',
                    'verification_document': SimpleUploadedFile(
                        'business_cert.pdf',
                        b'%PDF-1.4 business registration cert',
                        content_type='application/pdf',
                    ),
                    'password': 'Password123',
                    'confirm_password': 'Password123',
                },
                follow=True,
            )
            self.assertRedirects(reg_res, reverse('services:provider_login'))
            provider = ServiceProvider.objects.get(business_name='TechCare Solutions')
            self.assertEqual(provider.verification_status, 'pending')
            self.assertTrue(bool(provider.verification_document))

            # Non-staff cannot view provider verification document
            self.client.force_login(self.customer)
            doc_url = reverse('services:admin_provider_document', args=[provider.pk])
            self.assertEqual(self.client.get(doc_url).status_code, 302)
            self.assertNotContains(self.client.get(reverse('services:providers')), 'TechCare Solutions')

            # 2. Admin views document and verifies provider
            self.client.force_login(self.staff)
            self.assertContains(self.client.get(reverse('services:admin_provider_list')), 'business_cert.pdf')
            doc_res = self.client.get(doc_url)
            self.assertEqual(doc_res.status_code, 200)
            doc_res.close()
            verify_res = self.client.post(
                reverse('services:admin_provider_list'),
                {'provider_id': str(provider.pk), 'decision': 'verified'},
                follow=True,
            )
            self.assertEqual(verify_res.status_code, 200)
            provider.refresh_from_db()
            self.assertEqual(provider.verification_status, 'verified')

        # 3. Customer finds verified provider and submits service request
        self.client.force_login(self.customer)
        self.assertContains(self.client.get(reverse('services:providers')), 'TechCare Solutions')
        sr_res = self.client.post(
            reverse('services:request_create'),
            {
                'product': str(self.product.pk),
                'provider': str(provider.pk),
                'issue_description': 'Laptop fan making loud noise during boot.',
            },
            follow=True,
        )
        self.assertRedirects(sr_res, reverse('services:request_list'))
        sr = ServiceRequest.objects.get(customer=self.customer)
        self.assertEqual(sr.status, 'pending')

        # 4. Provider logs in, adds a service, and completes the request
        self.client.force_login(provider.user)
        self.client.post(
            reverse('services:provider_dashboard'),
            {
                'action': 'add_service',
                'service_name': 'Cooling Fan Replacement',
                'category': 'Laptop & Computer',
                'supported_brand': 'ASUS',
                'description': 'OEM fan replacement and thermal paste service.',
            },
        )
        self.assertEqual(provider.offered_services.count(), 2)

        self.client.post(
            reverse('services:provider_dashboard'),
            {
                'action': 'update_status',
                'request_id': str(sr.pk),
                'status': 'completed',
                'provider_notes': 'Fan replaced and tested.',
            },
        )
        sr.refresh_from_db()
        self.assertEqual(sr.status, 'completed')

        # 5. Customer sees it in Repair History
        self.client.force_login(self.customer)
        hist_res = self.client.get(reverse('services:repair_history'))
        self.assertContains(hist_res, 'Fan replaced and tested.')

    def test_provider_requests_services_and_profile_pages(self):
        provider_user = User.objects.create_user(
            username='pro2@example.com',
            email='pro2@example.com',
            password='Password123',
        )
        provider = ServiceProvider.objects.create(
            user=provider_user,
            contact_name='Anita Sharma',
            phone='9876543210',
            business_name='HomeFix Services',
            city='Mumbai',
            address='44 Bandra West, Mumbai',
            services_summary='Appliance repair',
            supported_brands='LG, Whirlpool',
            verification_status='verified',
        )
        self.client.force_login(provider_user)

        # Provider Services page: add & delete
        svc_url = reverse('services:provider_services')
        self.client.post(
            svc_url,
            {
                'service_name': 'Compressor Check',
                'category': 'Home Appliances',
                'supported_brand': 'LG',
                'description': 'Full cooling inspection.',
            },
        )
        self.assertEqual(provider.offered_services.count(), 1)
        svc = provider.offered_services.first()
        self.client.post(reverse('services:provider_service_delete', args=[svc.pk]))
        self.assertEqual(provider.offered_services.count(), 0)

        # Provider Profile page: update
        prof_url = reverse('services:provider_profile')
        self.client.post(
            prof_url,
            {
                'provider_type': 'independent',
                'contact_name': 'Anita Sharma',
                'phone': '9123456789',
                'business_name': 'HomeFix Pro Services',
                'city': 'Pune',
                'address': '10 Koregaon Park, Pune',
                'services_summary': 'Home appliance diagnostics & repair',
                'product_categories': ['Home Appliances'],
                'supported_brands': 'LG, Whirlpool, Bosch',
            },
        )
        provider.refresh_from_db()
        self.assertEqual(provider.business_name, 'HomeFix Pro Services')
        self.assertEqual(provider.city, 'Pune')

        # Provider Requests page renders with customer phone number
        CustomerProfile.objects.create(
            user=self.customer,
            full_name='Customer One',
            phone='+91 98765 00001',
        )
        ServiceRequest.objects.create(
            customer=self.customer,
            product=self.product,
            provider=provider,
            issue_description='Checking customer phone visibility.',
        )
        req_res = self.client.get(reverse('services:provider_requests'))
        self.assertEqual(req_res.status_code, 200)
        self.assertContains(req_res, '+91 98765 00001')

    def test_admin_login_dashboard_users_and_provider_management(self):
        # Non-staff cannot log into admin portal
        bad_login = self.client.post(
            reverse('services:admin_login'),
            {'email': 'c@example.com', 'password': 'Password123'},
        )
        self.assertEqual(bad_login.status_code, 200)
        self.assertContains(bad_login, 'Invalid administrator credentials.')

        # Staff logs in and accesses Admin Console pages
        login_res = self.client.post(
            reverse('services:admin_login'),
            {'email': 'admin@example.com', 'password': 'Password123'},
            follow=True,
        )
        self.assertRedirects(login_res, reverse('services:admin_dashboard'))
        self.assertContains(login_res, 'Good morning, Administrator')

        users_res = self.client.get(reverse('services:admin_users'))
        self.assertContains(users_res, 'c@example.com')

        # Suspend and re-activate customer
        self.client.post(reverse('services:admin_users'), {'user_id': str(self.customer.pk)})
        self.customer.refresh_from_db()
        self.assertFalse(self.customer.is_active)

        self.client.post(reverse('services:admin_users'), {'user_id': str(self.customer.pk)})
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_active)

        self.assertEqual(self.client.get(reverse('services:admin_provider_management')).status_code, 200)

    def test_provider_filters_brand_authorisation_and_post_claim_selection(self):
        from claims.models import WarrantyClaim
        from .models import BrandAuthorisation

        auth_user = User.objects.create_user(username='auth@ex.com', email='auth@ex.com', password='Password123')
        ind_user = User.objects.create_user(username='ind@ex.com', email='ind@ex.com', password='Password123')

        auth_provider = ServiceProvider.objects.create(
            user=auth_user,
            provider_type='authorised',
            contact_name='Auth Owner',
            phone='9876543210',
            business_name='ASUS Official Care',
            city='Pune',
            address='1 MG Road',
            services_summary='Authorised laptop repair',
            product_categories='Laptop & Computer',
            supported_brands='ASUS, Dell',
            verification_status='verified',
        )
        asus_auth = BrandAuthorisation.objects.create(provider=auth_provider, brand='ASUS', status='pending')
        BrandAuthorisation.objects.create(provider=auth_provider, brand='Dell', status='pending')

        ind_provider = ServiceProvider.objects.create(
            user=ind_user,
            provider_type='independent',
            contact_name='Ind Owner',
            phone='9876543211',
            business_name='QuickFix Independent',
            city='Mumbai',
            address='2 Link Road',
            services_summary='Multi-brand repairs',
            product_categories='Laptop & Computer',
            supported_brands='ASUS, Apple',
            verification_status='verified',
        )

        # Admin approves only ASUS brand for auth_provider
        self.client.force_login(self.staff)
        self.client.post(
            reverse('services:admin_provider_list'),
            {
                'action': 'brand_decision',
                'provider_id': str(auth_provider.pk),
                'brand_auth_id': str(asus_auth.pk),
                'brand_decision': 'approved',
            },
        )
        self.assertTrue(auth_provider.is_authorised_for_brand('ASUS'))
        self.assertFalse(auth_provider.is_authorised_for_brand('Dell'))
        self.assertFalse(ind_provider.is_authorised_for_brand('ASUS'))

        # Customer Find Service Providers filters independently and combined
        self.client.force_login(self.customer)
        url = reverse('services:providers')
        self.assertContains(self.client.get(f'{url}?category=Laptop+%26+Computer&location=Pune'), 'ASUS Official Care')
        self.assertNotContains(self.client.get(f'{url}?category=Laptop+%26+Computer&location=Pune'), 'QuickFix Independent')
        self.assertContains(self.client.get(f'{url}?brand=Apple&location=Pune'), 'No matching service providers found')

        # Approved Warranty Claim for ASUS Laptop -> shows ASUS Official Care, NOT QuickFix Independent
        claim = WarrantyClaim.objects.create(
            customer=self.customer,
            product=self.product,
            issue_reason='Motherboard issue',
            claim_description='Laptop fails to power on after adapter check.',
            status='approved',
            admin_notes='Approved for authorised ASUS repair.',
        )
        sr_page = self.client.get(f"{reverse('services:request_create')}?claim={claim.pk}")
        self.assertContains(sr_page, 'ASUS Official Care')
        self.assertNotContains(sr_page, 'QuickFix Independent')

        # Independent provider cannot be forced into a warranty claim service request
        bad_post = self.client.post(
            reverse('services:request_create'),
            {
                'claim_id': str(claim.pk),
                'product': str(self.product.pk),
                'provider': str(ind_provider.pk),
                'issue_description': 'Trying to select independent provider under warranty.',
            },
        )
        self.assertEqual(bad_post.status_code, 200)
        self.assertEqual(ServiceRequest.objects.filter(warranty_claim=claim).count(), 0)

        # Valid submission with authorised provider succeeds
        good_post = self.client.post(
            reverse('services:request_create'),
            {
                'claim_id': str(claim.pk),
                'product': str(self.product.pk),
                'provider': str(auth_provider.pk),
                'issue_description': 'Motherboard diagnostic under approved warranty claim.',
            },
            follow=True,
        )
        self.assertRedirects(good_post, reverse('services:request_list'))
        sr = ServiceRequest.objects.get(warranty_claim=claim)
        self.assertEqual(sr.repair_type, 'warranty')

        # Completing the linked warranty service request automatically completes the claim
        self.client.force_login(auth_user)
        self.client.post(
            reverse('services:provider_requests'),
            {
                'request_id': str(sr.pk),
                'status': 'completed',
                'provider_notes': 'Warranty motherboard replacement completed.',
            },
        )
        claim.refresh_from_db()
        self.assertEqual(claim.status, 'completed')

    def test_customer_and_provider_messaging_flow(self):
        from .models import Conversation, Message

        prov_user = User.objects.create_user(
            username='chatprov@example.com',
            email='chatprov@example.com',
            password='Password123',
        )
        provider = ServiceProvider.objects.create(
            user=prov_user,
            provider_type='independent',
            contact_name='Chat Owner',
            phone='9876543210',
            business_name='ChatCare Services',
            city='Pune',
            address='5 JM Road',
            services_summary='General repairs',
            product_categories='Laptop & Computer',
            supported_brands='ASUS',
            verification_status='verified',
        )
        other_customer = User.objects.create_user(
            username='othercust@example.com',
            email='othercust@example.com',
            password='Password123',
        )

        # Customer starts conversation and sends a message
        self.client.force_login(self.customer)
        start_res = self.client.get(
            reverse('services:customer_start_conversation', args=[provider.pk]),
            follow=True,
        )
        conv = Conversation.objects.get(customer=self.customer, provider=provider)
        self.assertRedirects(
            start_res,
            reverse('services:customer_messages_detail', args=[conv.pk]),
        )

        # Empty message rejected
        empty_res = self.client.post(
            reverse('services:customer_messages_detail', args=[conv.pk]),
            {'body': '   '},
        )
        self.assertEqual(empty_res.status_code, 200)
        self.assertContains(empty_res, 'Please type a message before sending.')

        # Valid message saved
        self.client.post(
            reverse('services:customer_messages_detail', args=[conv.pk]),
            {'body': 'When can I bring my laptop for inspection?'},
        )
        self.assertEqual(Message.objects.filter(conversation=conv).count(), 1)

        # Other customer cannot access this conversation
        self.client.force_login(other_customer)
        self.assertEqual(
            self.client.get(reverse('services:customer_messages_detail', args=[conv.pk])).status_code,
            404,
        )

        # Provider cannot start conversation with unrelated customer
        self.client.force_login(prov_user)
        self.assertEqual(
            self.client.get(reverse('services:provider_start_conversation', args=[other_customer.pk])).status_code,
            404,
        )

        # Provider opens conversation (marks customer message as read) and replies
        prov_msg_res = self.client.get(
            reverse('services:provider_messages_detail', args=[conv.pk])
        )
        self.assertContains(prov_msg_res, 'When can I bring my laptop for inspection?')
        self.assertFalse(Message.objects.filter(conversation=conv, is_read=False).exists())

        self.client.post(
            reverse('services:provider_messages_detail', args=[conv.pk]),
            {'body': 'You can visit tomorrow at 11:00 AM.'},
        )
        self.assertEqual(Message.objects.filter(conversation=conv).count(), 2)
