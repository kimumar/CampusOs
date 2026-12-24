"""Django integration acceptance for M25C; run with the normal project test runner."""
from datetime import timedelta
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from django.test import Client
from unittest.mock import patch

from .models import StudentUser
from .subscription055i import billing_url


@override_settings(SESSION_COOKIE_SECURE=True,SESSION_COOKIE_HTTPONLY=True,CSRF_COOKIE_SECURE=True)
class M25CCareerEntitlementIntegration(TestCase):
    def setUp(self):
        self.now=timezone.now()
        self.free=StudentUser.objects.create_user(email='m25c-free@example.test',password='M25C!Free-pass',email_verified=True)
        self.plus=StudentUser.objects.create_user(email='m25c-plus@example.test',password='M25C!Plus-pass',email_verified=True,paid_until=self.now+timedelta(days=30))
        self.api=APIClient()
        self.web=Client()

    def test_free_direct_gigs_and_opportunities_apis_are_denied_without_inventory(self):
        self.api.force_authenticate(user=self.free)
        access=self.api.get('/api/v1/gigs/access/')
        self.assertEqual(access.status_code,200)
        self.assertFalse(access.data['allowed'])
        gigs=self.api.get('/api/v1/gigs/jobs/')
        self.assertEqual(gigs.status_code,403)
        opportunities=self.api.get('/api/v1/cwic/opportunities/')
        self.assertEqual(opportunities.status_code,403)

    def test_plus_direct_gigs_and_opportunities_apis_remain_available(self):
        self.api.force_authenticate(user=self.plus)
        with patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False):
            access=self.api.get('/api/v1/gigs/access/')
            self.assertEqual(access.status_code,200)
            self.assertTrue(access.data['allowed'])
            gigs=self.api.get('/api/v1/gigs/jobs/')
            self.assertEqual(gigs.status_code,200)
            opportunities=self.api.get('/api/v1/cwic/opportunities/')
            self.assertEqual(opportunities.status_code,200)

    def test_free_browser_locked_pages_are_inventory_free_and_no_store(self):
        self.web.force_login(self.free)
        for path,title in (('/app/gigs/','Campus Gigs'),('/app/opportunities/','Opportunities')):
            with self.subTest(path=path):
                response=self.web.get(path,secure=True)
                self.assertEqual(response.status_code,403)
                self.assertContains(response,title,status_code=403)
                self.assertIn('no-store',response['Cache-Control'])
                body=response.content.decode('utf-8')
                for forbidden in ('source_url','deadline','verified_total','matching opportunities','opportunity_id'):
                    self.assertNotIn(forbidden,body)

    def test_plus_browser_pages_remain_available(self):
        self.web.force_login(self.plus)
        with patch('accounts.student_web_r133.pending_required',return_value=False), \
             patch('accounts.student_opportunities_r137.pending_required',return_value=False):
            for path in ('/app/gigs/','/app/opportunities/'):
                with self.subTest(path=path):
                    response=self.web.get(path,secure=True)
                    self.assertEqual(response.status_code,200)
                    self.assertIn('no-store',response['Cache-Control'])

    @override_settings(DEBUG=True,CW_SUBSCRIPTION_EXTERNAL_CHECKOUT=True,PAYSTACK_SECRET_KEY='synthetic-no-network',CAMPUS_WALK_PUBLIC_URL='https://campuswalk.com')
    def test_store_profile_never_returns_external_checkout_but_website_profile_can(self):
        with override_settings(CW_TRUST_DISTRIBUTION='store'):
            self.assertIsNone(billing_url(self.free))
        with override_settings(CW_TRUST_DISTRIBUTION='compat-online'):
            self.assertEqual(billing_url(self.free),'https://campuswalk.com/billing/')

    @override_settings(DEBUG=False,CW_SUBSCRIPTION_EXTERNAL_CHECKOUT=True,PAYSTACK_SECRET_KEY='sk_live_m25c_test',
        CW_PAYSTACK_LIVE_CHECKOUT=True,CW_TRUST_REQUIRED=True,CW_OWNER_MFA_REQUIRED=True,
        CW_SUBSCRIPTION_PROVIDER_ONLY=True,CWIC_CANDIDATE_ENABLED=True,CAMPUS_WALK_PUBLIC_URL='https://campuswalk.com')
    def test_production_checkout_requires_the_complete_live_provider_gate(self):
        with override_settings(CW_TRUST_DISTRIBUTION='compat-online'):
            self.assertEqual(billing_url(self.free),'https://campuswalk.com/billing/')
        with override_settings(CW_TRUST_DISTRIBUTION='compat-online',CW_OWNER_MFA_REQUIRED=False):
            self.assertIsNone(billing_url(self.free))

    @override_settings(DEBUG=True,CW_SUBSCRIPTION_EXTERNAL_CHECKOUT=True,PAYSTACK_SECRET_KEY='synthetic-no-network',CAMPUS_WALK_PUBLIC_URL='http://campuswalk.com')
    def test_unverified_http_checkout_origin_is_rejected(self):
        with override_settings(CW_TRUST_DISTRIBUTION='compat-online'):
            self.assertIsNone(billing_url(self.free))
