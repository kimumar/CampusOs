"""Synthetic ORM and API cases; no actual payments, external delivery or model."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APIRequestFactory, force_authenticate
from accounts.models import StudentUser, SubscriptionPayment, CommerceReceiptM01
from accounts.remote_enforcement_m11_r36 import fresh_content_state
from cwic.feature_gateway_r158 import generation_owner
from cwic.models import FeatureSwitch
from . import test_sponsorship_m05_runtime as sponsor_fixtures

@override_settings(CW_TRUST_ENABLED=False)
class AcademicConsumerParity(TestCase):
    def setUp(self):
        self.free=StudentUser.objects.create_user('r198-free@example.test',email_verified=True)
        self.life=StudentUser.objects.create_user('r198-life@example.test',email_verified=True,complimentary_lifetime=True)
        self.paid=StudentUser.objects.create_user('r198-paid@example.test',email_verified=True,paid_until=timezone.now()+timedelta(days=2))
        self.admin=StudentUser.objects.create_superuser('r198-admin@example.test','SyntheticOnly!')
        now=timezone.now();end=self.paid.paid_until
        payment=SubscriptionPayment.objects.create(user=self.paid,plan='monthly',external_reference='r198-paid',amount_ngn=700,verified=True,verified_at=now,service_starts_at=now,service_ends_at=end)
        CommerceReceiptM01.objects.create(user=self.paid,payment=payment,provider='paystack',reference='r198-paid',sandbox=False,amount_kobo=70000,expires_at=end)
        self.api=APIClient()
    def get(self,u,path):
        self.api.force_authenticate(u);return self.api.get('/api/v1/auth/'+path)
    def test_free_plus_lifetime_matrix(self):
        for u,paid in ((self.free,False),(self.paid,True),(self.life,True)):
            with self.subTest(user=u.email):
                self.assertIsNotNone(fresh_content_state(u,'academics',paid=paid))
                self.assertEqual(self.get(u,'academic/dashboard-layout/').status_code,200 if paid else 403)
                resp=self.get(u,'academic/usage/status/');self.assertEqual(resp.status_code,200);self.assertEqual(resp.data['unlimited'],paid);self.assertIn('no-store',resp['Cache-Control'])
                self.assertEqual(self.get(u,'academic-records/').status_code,200)
                self.assertEqual(generation_owner(u,'chat') is not None,paid)
    def test_stale_identity_and_downgrade(self):
        stale=StudentUser.objects.get(pk=self.life.pk)
        StudentUser.objects.filter(pk=stale.pk).update(complimentary_lifetime=False)
        self.assertEqual(self.get(stale,'academic/dashboard-layout/').status_code,403)
        self.assertFalse(self.get(stale,'academic/usage/status/').data['unlimited'])
        self.assertIsNone(generation_owner(stale,'chat'))
        StudentUser.objects.filter(pk=stale.pk).update(is_active=False)
        self.assertEqual(self.get(stale,'academic-records/').status_code,403)
    def test_switch_does_not_remove_owned_recovery(self):
        FeatureSwitch.objects.create(feature='academics',enabled=False,changed_by=self.admin)
        self.assertEqual(self.get(self.life,'academic/usage/status/').status_code,403)
        self.assertEqual(self.get(self.life,'academic/dashboard-layout/').status_code,403)
        self.assertEqual(self.get(self.life,'academic-records/').status_code,200)
        self.assertIsNone(generation_owner(self.life,'chat'))
    def test_dashboard_downgrade_during_projection(self):
        from accounts import dashboard_layout_r86 as service
        original=service.snapshot
        def revoke(row):
            StudentUser.objects.filter(pk=self.life.pk).update(complimentary_lifetime=False)
            return original(row)
        with patch.object(service,'snapshot',side_effect=revoke):
            result=self.get(self.life,'academic/dashboard-layout/')
        self.assertEqual(result.status_code,403);self.assertNotIn('layout',result.data)
    def test_model_result_denied_after_authorization_changes(self):
        from cwic.academic_assistant_views_r90 import academic_generation
        factory=APIRequestFactory();request=factory.post('/api/v1/auth/academic/assistant/generate/',{'excerpt':'Water boils at a temperature dependent on pressure.','question':'Explain pressure','mode':'explain','consent':True},format='json',HTTP_IDEMPOTENCY_KEY='00000000-0000-4000-8000-000000000001')
        force_authenticate(request,user=self.life)
        with patch('cwic.academic_assistant_views_r90.permitted',side_effect=[True,False]),patch('cwic.academic_assistant_views_r90.run_paid',return_value={'answer':'synthetic secret'}):
            result=academic_generation(request)
        self.assertEqual(result.status_code,403);self.assertNotIn('answer',result.data)

class FundedSponsorConsumers(sponsor_fixtures.SponsorshipRuntimeM05):
    @patch('accounts.sponsorship_m05.enabled',return_value=True)
    def test_sponsor_has_same_academic_consumers_as_plus(self,_):
        from .sponsorship_m05 import fund,allocate,revoke_seat
        agreement=fund(self.owner,self.agreement.pk,self.line.pk,self.bank)
        seat=allocate(self.owner,agreement.pk,self.student.pk)
        self.student.refresh_from_db();api=APIClient();api.force_authenticate(self.student)
        self.assertIsNotNone(generation_owner(self.student,'chat'))
        self.assertEqual(api.get('/api/v1/auth/academic/dashboard-layout/').status_code,200)
        self.assertTrue(api.get('/api/v1/auth/academic/usage/status/').data['unlimited'])
        revoke_seat(self.owner,seat.pk)
        self.assertEqual(api.get('/api/v1/auth/academic/dashboard-layout/').status_code,403)
        self.assertFalse(api.get('/api/v1/auth/academic/usage/status/').data['unlimited'])
