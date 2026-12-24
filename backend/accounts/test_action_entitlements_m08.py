from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from unittest.mock import patch


@override_settings(CWIC_CANDIDATE_ENABLED=True, CW_TRUST_ENABLED=False)
class ActionEntitlementM08(TestCase):
    def setUp(self):
        User=get_user_model()
        self.free=User.objects.create_user(email='action-free@example.test',email_verified=True)
        self.unverified=User.objects.create_user(email='action-unverified@example.test',email_verified=False)
        self.life=User.objects.create_user(email='action-life@example.test',email_verified=True,complimentary_lifetime=True)
        self.expired=User.objects.create_user(email='action-expired@example.test',email_verified=True,paid_until=timezone.now()-timedelta(days=1))
        self.client=APIClient()

    def test_career_routes_reject_nonpaid_before_lookup_or_write(self):
        actions=(('get','jobs/'),('get','jobs/999999/'),('post','jobs/999999/report/'),('get','applications/'))
        for user in (None,self.free,self.expired,self.unverified):
            self.client.force_authenticate(user)
            for method,path in actions:
                with self.subTest(user=getattr(user,'pk',None),path=path):
                    response=getattr(self.client,method)('/api/v1/gigs/'+path)
                    # Safety report of an unknown listing is non-disclosing and creates no row.
                    if path.endswith("/report/") and user in (self.free,self.expired):
                        from campus_gigs.models import JobReport055j
                        self.assertEqual(response.status_code,404)
                        self.assertFalse(JobReport055j.objects.filter(reporter=user).exists())
                    else:self.assertIn(response.status_code,(401,403))

    def test_free_academic_records_and_lifetime_access_preserved(self):
        self.client.force_authenticate(self.free)
        self.assertEqual(self.client.get('/api/v1/auth/academic-records/').status_code,200)
        self.client.force_authenticate(self.life)
        self.assertTrue(self.client.get('/api/v1/gigs/access/').json()['allowed'])

    def test_unverified_wallet_and_withdrawal_denied(self):
        self.client.force_authenticate(self.unverified)
        for method,path in (('get','earnings/'),('get','withdrawals/'),('post','withdrawals/')):
            with self.subTest(path=path,method=method):
                self.assertEqual(getattr(self.client,method)('/api/v1/auth/commerce/'+path,secure=True).status_code,403)

    def test_disabled_google_verification_cannot_call_provider(self):
        self.client.force_authenticate(self.free)
        with patch('accounts.google_billing_m01.enabled',return_value=False),patch('accounts.commerce_views_m01.verify_purchase') as provider:
            response=self.client.post('/api/v1/auth/commerce/play/verify/',{'token':'fixture'},format='json',secure=True)
            self.assertEqual(response.status_code,403);provider.assert_not_called()

    def test_unverified_billing_status_denied_before_lookup(self):
        self.client.force_authenticate(self.unverified)
        with patch('accounts.commerce_views_m01.google_status') as status:
            self.assertEqual(self.client.get('/api/v1/auth/commerce/play/status/',secure=True).status_code,403)
            status.assert_not_called()
