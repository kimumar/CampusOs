from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from django.urls import reverse
from cwic.models import PolicyDocument
from .models import StudentUser,BusinessPolicyM09,StudentReferralAttribution,PersonalPolicyActivationM13
from .business_m09 import publish,publish_owner_configuration,current
from .business_rules_m09 import defaults
from .scheduled_policy_m09_r31 import apply_due,status,cancel,last_result
from .withdrawal_policy_m14 import active_minimum
from .personal_policy_m13 import legacy_student_reward_allowed

@override_settings(DEBUG=False,CW_M13_PERSONAL_POLICY_ENABLED=True,CW_M14_FINANCIAL_CORE_ENABLED=True,CW_OWNER_MFA_REQUIRED=True,CW_TRUST_REQUIRED=True,CWIC_CANDIDATE_ENABLED=True,CW_STUDENT_CASH_REFERRALS='all')
class M09R31ORM(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser('r31-owner@example.test','Test-only-password-123!')
        self.old=publish(self.owner,defaults(),'Initial fixture',0)
    def queue(self):
        p=defaults();p['minimum_payout_kobo']=150000
        due=timezone.now()+timedelta(minutes=10)
        row=publish_owner_configuration(self.owner,p,'Prospective change',self.old.pk,due)
        return row,due
    def test_future_activation_is_atomic_and_idempotent(self):
        row,due=self.queue()
        self.assertEqual(current()[0].pk,self.old.pk)
        self.assertEqual(active_minimum()[1],100000)
        self.assertEqual(apply_due()['state'],'pending')
        with patch('django.utils.timezone.now',return_value=due+timedelta(seconds=5)):
            result=apply_due();self.assertEqual(result['state'],'applied')
            self.assertEqual(current()[0].pk,result['policy'])
            self.assertEqual(active_minimum()[1],150000)
            self.assertGreaterEqual(current()[0].effective_at,due)
            self.assertEqual(apply_due()['state'],'none')
        self.assertEqual(BusinessPolicyM09.objects.count(),2)
        self.assertEqual(last_result()['schedule'],row.pk)
    def test_cancel_and_conflict(self):
        row,due=self.queue()
        with self.assertRaises(ValueError):publish_owner_configuration(self.owner,defaults(),'Conflict',self.old.pk)
        cancel(self.owner,row.pk,'Cancelled fixture')
        with patch('django.utils.timezone.now',return_value=due+timedelta(seconds=5)):
            self.assertEqual(apply_due()['state'],'none')
        self.assertEqual(BusinessPolicyM09.objects.count(),1)
    def test_stale_schedule_never_partially_activates(self):
        row,due=self.queue();publish(self.owner,defaults(),'Other revision',self.old.pk)
        with patch('django.utils.timezone.now',return_value=due+timedelta(seconds=5)):
            self.assertEqual(apply_due()['state'],'review')
        self.assertEqual(active_minimum()[1],100000)
        self.assertIsNone(status())
    def test_historical_document_unchanged_with_prospective_disclosure(self):
        doc=PolicyDocument.objects.create(key='terms',version=1,title='Historical terms',body='Original monthly price ₦1,000.',published_at=timezone.now())
        response=self.client.get(reverse('cw_terms_of_service'))
        self.assertContains(response,'Subsequent monthly price: ₦700')
        self.assertContains(response,'Any historical subscription price')
        doc.refresh_from_db();self.assertEqual(doc.body,'Original monthly price ₦1,000.')
    def test_new_missing_binding_does_not_use_legacy_terms(self):
        ref=StudentUser.objects.create_user(email='r31-ref@example.test',password='Test-only-password-123!')
        a=StudentUser.objects.create_user(email='r31-old@example.test',password='Test-only-password-123!')
        b=StudentUser.objects.create_user(email='r31-new@example.test',password='Test-only-password-123!')
        old=StudentReferralAttribution.objects.create(user=a,referrer=ref)
        PersonalPolicyActivationM13.objects.create(policy=self.old,actor=self.owner,reason='Fixture approval')
        new=StudentReferralAttribution.objects.create(user=b,referrer=ref)
        self.assertTrue(legacy_student_reward_allowed(old));self.assertFalse(legacy_student_reward_allowed(new))
