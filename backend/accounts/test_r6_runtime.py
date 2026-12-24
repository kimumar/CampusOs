"""Prepared isolated ORM acceptance; no live financial or provider calls."""
from datetime import timedelta
from django.test import TestCase,override_settings
from django.utils import timezone
from .models import StudentUser,StudentCommissionM01,SubscriptionPayment,CommerceReceiptM01
from .business_m09 import publish
from .business_rules_m09 import defaults
from .personal_policy_m13 import activate,expected_amount,public_terms
from .referral_binding_m13 import register_referral
from .commerce_m01 import accrue_commission
from .withdrawals_m01 import wallet

@override_settings(DEBUG=False,CW_M13_PERSONAL_POLICY_ENABLED=True,CW_OWNER_MFA_REQUIRED=True,CW_TRUST_REQUIRED=True,CWIC_CANDIDATE_ENABLED=True,CW_STUDENT_CASH_REFERRALS='all')
class R6Runtime(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_user(email='r6-owner@example.test',email_verified=True,is_staff=True,is_superuser=True)
        self.ref=StudentUser.objects.create_user(email='r6-ref@example.test',email_verified=True)
        self.buyer=StudentUser.objects.create_user(email='r6-buyer@example.test',email_verified=True)
        self.next=StudentUser.objects.create_user(email='r6-next@example.test',email_verified=True)
        p=defaults();p['ordinary_commissions']=[7500,20000]
        self.version=publish(self.owner,p,'Synthetic',0)
    def receipt(self,user,start,number,amount):
        end=start+timedelta(days=30)
        payment=SubscriptionPayment.objects.create(user=user,plan='monthly',amount_ngn=amount,external_reference='r6-'+str(user.pk)+'-'+str(number),verified=True,verified_at=start,service_starts_at=start,service_ends_at=end)
        return CommerceReceiptM01.objects.create(user=user,provider='paystack',reference=payment.external_reference,payment=payment,sandbox=False,amount_kobo=amount*100,expires_at=end)
    def test_legacy_and_new_policy(self):
        old=register_referral(self.buyer,self.ref)
        self.assertIsNone(old.policy_binding_m13.personal_activation_id)
        a=activate(self.owner,self.version.pk,0,'Synthetic approval')
        new=register_referral(self.next,self.ref);self.assertEqual(new.policy_binding_m13.personal_activation_id,a.pk)
        old_receipt=self.receipt(self.buyer,timezone.now(),1,300);accrue_commission(old_receipt)
        receipt=self.receipt(self.next,timezone.now(),1,300);accrue_commission(receipt);accrue_commission(receipt)
        row=StudentCommissionM01.objects.get(receipt=receipt)
        self.assertEqual(row.amount_kobo,7500);self.assertEqual(expected_amount(row),7500)
        self.assertEqual(StudentCommissionM01.objects.get(receipt=old_receipt).amount_kobo,5000)
        self.assertEqual(wallet(self.ref)['available_kobo'],0);self.assertEqual(wallet(self.ref)['pending_kobo'],12500)
        p=defaults();p['ordinary_commissions']=[10000];v=publish(self.owner,p,'Synthetic edit',self.version.pk);activate(self.owner,v.pk,a.pk,'New prospective policy')
        self.assertEqual(expected_amount(row),7500);self.assertEqual(public_terms(self.ref)['maximum_kobo'],10000)
    def test_stale_and_owner_activation(self):
        with self.assertRaises(PermissionError):activate(self.ref,self.version.pk,0,'Denied')
        with self.assertRaises(ValueError):activate(self.owner,self.version.pk,999,'Stale')
    def test_ambiguous_history_no_duplicate(self):
        activate(self.owner,self.version.pk,0,'Synthetic');register_referral(self.buyer,self.ref)
        start=timezone.now();one=self.receipt(self.buyer,start,1,300);accrue_commission(one)
        two=self.receipt(self.buyer,start+timedelta(days=1),2,1000);accrue_commission(two)
        self.assertEqual(StudentCommissionM01.objects.filter(receipt__user=self.buyer).count(),1)
        self.assertEqual(expected_amount(StudentCommissionM01.objects.get(receipt=one)),0)
