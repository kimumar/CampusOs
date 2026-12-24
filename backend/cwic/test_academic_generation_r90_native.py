"""Staged native Django fixtures: provider and transport are never contacted."""
from contextlib import nullcontext
from cwic.model_admission_r96 import _fenced

def fake_admission(lane="staging_benchmark", *, authorize=None):
    return _fenced(lambda:None)
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate
from django.contrib.auth import get_user_model
from cwic.academic_assistant_views_r90 import academic_generation
from cwic.generation_entitlement_r99 import eligible
from accounts.models import CommerceReceiptM01, SubscriptionPayment

class GenerationNativeR90(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user('r99-free@example.test',email_verified=True)
        self.factory=APIRequestFactory()
        self.payload={'excerpt':'The temperature at which water boils depends on ambient pressure.','question':'Explain the relationship','mode':'explain','consent':True}
    def call(self,auth=True,payload=None):
        request=self.factory.post('/api/v1/auth/academic/assistant/generate/',payload or self.payload,format='json',HTTP_IDEMPOTENCY_KEY='00000000-0000-4000-8000-000000000001')
        if auth:force_authenticate(request,user=self.user)
        return academic_generation(request)
    def test_missing_idempotency_key_is_rejected_before_inference(self):
        request=self.factory.post('/api/v1/auth/academic/assistant/generate/',self.payload,format='json')
        force_authenticate(request,user=self.user)
        with patch('cwic.academic_assistant_views_r90.permitted',return_value=True), \
             patch('cwic.academic_assistant_views_r90.run_paid') as run:
            result=academic_generation(request)
        self.assertEqual(result.status_code,400)
        run.assert_not_called()

    def test_unauthenticated(self):self.assertIn(self.call(auth=False).status_code,(401,403))
    def test_entitlement_branches(self):
        now=timezone.now();end=now+timedelta(days=14)
        self.assertFalse(eligible(self.user,now))
        self.user.sponsored_until=end;self.user.complimentary_until=end;self.user.paid_until=end
        self.assertFalse(eligible(self.user,now))
        payment=SubscriptionPayment.objects.create(user=self.user,plan='monthly',external_reference='r99-paid',amount_ngn=1000,verified=True,verified_at=now,service_starts_at=now,service_ends_at=end)
        receipt=CommerceReceiptM01.objects.create(user=self.user,payment=payment,provider='paystack',reference='r99-paid',sandbox=True,amount_kobo=100000,expires_at=end)
        self.assertFalse(eligible(self.user,now));receipt.sandbox=False;receipt.save(update_fields=['sandbox'])
        self.assertTrue(eligible(self.user,now));self.assertFalse(eligible(self.user,end))
        receipt.state='revoked';receipt.save(update_fields=['state']);self.assertFalse(eligible(self.user,now))
        self.user.complimentary_lifetime=True;self.assertTrue(eligible(self.user,now));self.assertTrue(eligible(self.user,end))
        self.user.is_active=False;self.assertFalse(eligible(self.user,now))
    @patch('cwic.academic_assistant_views_r90.permitted',return_value=True)
    @patch.dict('os.environ',{'CW_ACADEMIC_LOCAL_AI_R90':'0'})
    def test_disabled_no_model_call(self,permitted):
        with patch('cwic.academic_assistant_views_r90.generate') as generate:
            self.assertEqual(self.call().status_code,503);generate.assert_not_called()
    def test_consent_and_revocation(self):
        base='cwic.academic_assistant_views_r90.'
        policy={'model':'local-model','per_minute':3,'per_day':30}
        with patch(base+'configured_policy',return_value=policy),patch(base+'admission',side_effect=fake_admission),patch(base+'model_attempt',side_effect=nullcontext),patch('cwic.inference_budget_r158.reserve_student_inference',side_effect=lambda *a,**kw:kw['check']()),patch('cwic.inference_budget_r158.capacity',return_value=(7200,'reviewed')),patch('cwic.model_policy_r99.configured_policy',return_value=policy),patch(base+'verify_installed'),patch(base+'permitted',return_value=True) as permitted,patch(base+'generate',return_value={'generated':True,'verified':False}) as generate:
            self.assertEqual(self.call(payload={**self.payload,'consent':False}).status_code,400);generate.assert_not_called()
            def revoked(*args,**kwargs):
                permitted.return_value=False
                return {'generated':True,'verified':False}
            generate.side_effect=revoked
            self.assertEqual(self.call().status_code,403);generate.assert_called_once()
    def test_semantic_denial_is_not_published(self):
        from cwic.semantic_safety_r131 import SafetyRejected
        base='cwic.academic_assistant_views_r90.'
        policy={'model':'local-model','per_minute':3,'per_day':30}
        with patch(base+'configured_policy',return_value=policy),patch(base+'admission',side_effect=fake_admission),patch(base+'model_attempt',side_effect=nullcontext),patch('cwic.inference_budget_r158.reserve_student_inference',side_effect=lambda *a,**kw:kw['check']()),patch('cwic.inference_budget_r158.capacity',return_value=(7200,'reviewed')),patch('cwic.model_policy_r99.configured_policy',return_value=policy),patch(base+'verify_installed'),patch(base+'permitted',return_value=True),patch(base+'generate',side_effect=SafetyRejected('rejected')):
            result=self.call();self.assertEqual(result.status_code,400);self.assertNotIn('answer',result.data);self.assertEqual(result['Cache-Control'],'private, no-store')
    def test_phase_permission_rechecked_before_next_inference(self):
        base='cwic.academic_assistant_views_r90.'
        policy={'model':'local-model','per_minute':3,'per_day':30}
        allowed=[True]
        def fake_generation(*args,check,plus=True):
            allowed[0]=False
            check();self.fail('Revoked request must not continue')
        with patch(base+'configured_policy',return_value=policy),patch(base+'admission',side_effect=fake_admission),patch(base+'model_attempt',side_effect=nullcontext),patch('cwic.inference_budget_r158.reserve_student_inference',side_effect=lambda *a,**kw:kw['check']()),patch('cwic.inference_budget_r158.capacity',return_value=(7200,'reviewed')),patch('cwic.model_policy_r99.configured_policy',return_value=policy),patch(base+'verify_installed'),patch(base+'permitted',side_effect=lambda request:allowed[0]),patch(base+'generate',side_effect=fake_generation):
            result=self.call();self.assertEqual(result.status_code,403);self.assertNotIn('answer',result.data)
