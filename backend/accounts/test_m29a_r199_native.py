"""Synthetic database/API acceptance tests, not executed in portable build."""
from datetime import timedelta
from django.test import TestCase,override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from accounts.models import StudentUser,SubscriptionPayment,CommerceReceiptM01
from accounts.remote_enforcement_m11_r36 import fresh_content_state
from campus_gigs.policy import premium_eligible
from accounts import test_sponsorship_m05_runtime as sponsor_fixtures
from unittest.mock import patch

@override_settings(CW_TRUST_ENABLED=False,CW_OPPORTUNITIES_ENABLED=True)
class CommercialEntitlementConsumers(TestCase):
    def setUp(self):
        self.free=StudentUser.objects.create_user('r199-free@example.test',email_verified=True)
        self.life=StudentUser.objects.create_user('r199-life@example.test',email_verified=True,complimentary_lifetime=True)
        end=timezone.now()+timedelta(days=2)
        self.paid=StudentUser.objects.create_user('r199-paid@example.test',email_verified=True,paid_until=end)
        now=timezone.now();payment=SubscriptionPayment.objects.create(user=self.paid,plan='monthly',external_reference='r199-paid',amount_ngn=700,verified=True,verified_at=now,service_starts_at=now,service_ends_at=end)
        CommerceReceiptM01.objects.create(user=self.paid,payment=payment,provider='paystack',reference='r199-paid',sandbox=False,amount_kobo=70000,expires_at=end)
        self.api=APIClient()
    def get(self,u,path):
        self.api.force_authenticate(u);return self.api.get('/api/v1/'+path)
    def test_paid_catalogue_and_owned_rights(self):
        for u,paid in ((self.free,False),(self.paid,True),(self.life,True)):
            with self.subTest(account=u.email):
                self.assertEqual(premium_eligible(u),paid)
                self.assertEqual(self.get(u,'gigs/access/').data['allowed'],paid)
                self.assertEqual(self.get(u,'gigs/applications/').status_code,200 if paid else 403)
                self.assertEqual(self.get(u,'cwic/opportunities/').status_code,200 if paid else 403)
                self.assertEqual(self.get(u,'cwic/worklife/').status_code,200)
    def test_return_after_downgrade(self):
        from campus_gigs import application055k
        self.api.force_authenticate(self.life)
        with patch.object(application055k,'premium_eligible',side_effect=[True,False]):
            result=self.api.get('/api/v1/gigs/applications/')
        self.assertEqual(result.status_code,403);self.assertNotIn('results',result.data)
    def test_retired_pulse_and_personal_sync(self):
        for u in (self.free,self.life,self.paid):
            for period in ('today','week','month'):
                r=self.get(u,'auth/community-pulse/'+period+'/');self.assertEqual(r.status_code,410);self.assertIn('no-store',r['Cache-Control'])
            self.assertEqual(self.get(u,'auth/academic-progress/').status_code,200)
    def test_free_only_ads_policy(self):
        from accounts.campaign_delivery_r65 import placement_context_allowed
        with patch('accounts.group_f_r75.privacy_ready',return_value=True),patch('accounts.assessment_guard_r147.active',return_value=False):
            self.assertTrue(placement_context_allowed(self.free,'home'))
            for u in (self.life,self.paid):self.assertFalse(placement_context_allowed(u,'home'))
            self.assertFalse(placement_context_allowed(self.free,'pulse'))

class FundedSponsorCommercial(sponsor_fixtures.SponsorshipRuntimeM05):
    @patch('accounts.sponsorship_m05.enabled',return_value=True)
    def test_funded_sponsor_and_revocation(self,_):
        from accounts.sponsorship_m05 import fund,allocate,revoke_seat
        agreement=fund(self.owner,self.agreement.pk,self.line.pk,self.bank)
        seat=allocate(self.owner,agreement.pk,self.student.pk)
        self.student.refresh_from_db();self.assertTrue(premium_eligible(self.student))
        self.assertIsNone(fresh_content_state(self.student,'connect',paid=False))
        revoke_seat(self.owner,seat.pk);self.assertFalse(premium_eligible(self.student))
