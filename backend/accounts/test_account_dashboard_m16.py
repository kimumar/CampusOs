"""Django ORM/API tests for the unified M16 student dashboard contract.
Run with `python manage.py test accounts.test_account_dashboard_m16` on the owner environment.
"""
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from .models import StudentUser, StudentReferralCode
from .dashboard_sync_rules_m16 import snapshot_digest


@override_settings(
    CW_TRUST_ENABLED=False,
    CW_TRUST_DISTRIBUTION='store',
    CWIC_CANDIDATE_ENABLED=False,
    CW_OPPORTUNITIES_ENABLED=False,
    CW_STUDENT_CASH_REFERRALS='disabled',
)
class AccountDashboardM16ApiTests(TestCase):
    def setUp(self):
        self.user=StudentUser.objects.create_user('m16-dashboard@example.test','TestOnly-Password-849!',email_verified=True)
        self.client=APIClient()
        self.client.force_authenticate(self.user)

    def test_single_snapshot_contains_referrals_withdrawals_subscription_and_entitlements(self):
        response=self.client.get('/api/v1/auth/commerce/dashboard/')
        self.assertEqual(response.status_code,200)
        payload=response.data
        for key in ('referrals','withdrawals','subscription','entitlements','dashboard_contract','snapshot_sha256'):
            self.assertIn(key,payload)
        self.assertEqual(payload['account_id'],str(self.user.pk))
        self.assertEqual(payload['snapshot_sha256'],snapshot_digest(payload))
        self.assertEqual(response['ETag'],'"'+payload['snapshot_sha256']+'"')
        self.assertIn('no-store',response['Cache-Control'])

    def test_dashboard_read_does_not_create_referral_code_or_financial_records(self):
        response=self.client.get('/api/v1/auth/commerce/dashboard/')
        self.assertEqual(response.status_code,200)
        self.assertIsNone(response.data['referrals']['code'])
        self.assertFalse(StudentReferralCode.objects.filter(user=self.user).exists())

    def test_unverified_account_cannot_read_financial_snapshot(self):
        self.user.email_verified=False;self.user.save(update_fields=['email_verified'])
        response=self.client.get('/api/v1/auth/commerce/dashboard/')
        self.assertEqual(response.status_code,403)
