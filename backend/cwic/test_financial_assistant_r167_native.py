"""Staged native ORM acceptance; never calls a real payment provider."""
from datetime import timedelta
from unittest.mock import patch
import uuid
from django.test import TestCase
from django.utils import timezone
from accounts.models import StudentUser, StudentReferralAttribution, StudentWithdrawalM01, RewardLedgerEntryM14, AmbassadorAppointmentM12, SubscriptionPayment, CommerceReceiptM01
from cwic.models import University
from .assistant_contract_r136 import Authority, ContractDenied
from . import financial_assistant_r167 as f

class FinancialAssistantNativeR167(TestCase):
    def setUp(self):
        self.a=StudentUser.objects.create_user(email='m26b-a@example.test',email_verified=True)
        self.b=StudentUser.objects.create_user(email='m26b-b@example.test',email_verified=True)
        self.c=StudentUser.objects.create_user(email='m26b-c@example.test',email_verified=True)
        self.now=timezone.now()
        self.auth=Authority(str(self.a.pk),str(self.a.browser_security_epoch),frozenset({'account'}))
    def test_cross_account_subject_and_fields_denied(self):
        with self.assertRaises(ContractDenied): f.checked_owner(self.b,self.auth)
        with self.assertRaises(ContractDenied): f.read('finance.referrals.read',{'user':str(self.b.pk)},self.auth,self.auth,user=self.a)
    def test_referral_count_scoped_no_identity_or_sandbox(self):
        StudentReferralAttribution.objects.create(user=self.c,referrer=self.a)
        with patch('accounts.personal_policy_m13.public_terms',return_value={'cash_mode':'disabled'}),patch('accounts.withdrawals_m01.wallet',return_value={'qualified_kobo':12345,'reward_ledger_qualified_kobo':0,'pending_kobo':0}):
            a='\n'.join(f.referrals(self.a));b='\n'.join(f.referrals(self.b))
        self.assertIn('Recorded invited students: 1',a);self.assertIn('Recorded invited students: 0',b)
        self.assertIn('₦123.45',a);self.assertNotIn(self.c.email,a)
    def test_ledger_net_own_records(self):
        for user,amount,key in ((self.a,123456,'m26b-own'),(self.b,987654,'m26b-other')):
            RewardLedgerEntryM14.objects.create(beneficiary=user,category='annual_profit_share',source_key=key,source_type='fixture',source_id=1,amount_kobo=amount)
        lines='\n'.join(f.ledger_section(self.a,'annual_profit_share'))
        self.assertIn('₦1,234.56',lines);self.assertNotIn('₦9,876.54',lines)
    def test_suspended_and_expired_role(self):
        owner=StudentUser.objects.create_user(email='m26b-owner@example.test',email_verified=True,is_staff=True,is_superuser=True)
        uni=University.objects.create(code='m26b-test',name='M26B Test University')
        row=AmbassadorAppointmentM12.objects.create(user=self.a,university=uni,role='lead',state='active',agreement_text='Fixture',agreement_digest='a'*64,appointed_by=owner,service_until=self.now+timedelta(days=2))
        with patch('accounts.business_m09.institution_eligible',return_value=True):
            self.assertTrue(f.role_state(self.a,self.now)[-1]);self.assertFalse(f.role_state(self.a,self.now+timedelta(days=3))[-1]);self.assertIsNone(f.role_state(self.b,self.now))
        row.state='suspended';row.save(update_fields=['state']);self.assertIsNone(f.role_state(self.a,self.now))
    def test_withdrawal_history_scope_and_bank_privacy(self):
        for user,amount in ((self.a,123456),(self.b,987654)):
            StudentWithdrawalM01.objects.create(referrer=user,request_key=uuid.uuid4(),amount_kobo=amount,state='cancelled',destination_bank='999999',destination_last4='9999')
        with patch('accounts.withdrawals_m01.wallet',return_value={'available_kobo':0,'minimum_payout_kobo':100000}),patch('accounts.withdrawals_m01.enabled',return_value=False):
            lines='\n'.join(f.withdrawals(self.a))
        self.assertIn('₦1,234.56',lines);self.assertNotIn('₦9,876.54',lines);self.assertNotIn('9999',lines)
    def test_subscription_receipt_scope_and_provider_snapshot(self):
        end=self.now+timedelta(days=28)
        p=SubscriptionPayment.objects.create(user=self.a,plan='monthly',external_reference='m26b-verified-reference',amount_ngn=700,verified=True,verified_at=self.now,service_starts_at=self.now-timedelta(days=1),service_ends_at=end)
        CommerceReceiptM01.objects.create(user=self.a,provider='paystack',reference=p.external_reference,payment=p,sandbox=False,amount_kobo=70000,state='verified',expires_at=end)
        with patch('cwic.access056.decisions',return_value={'state':'paid','paid_access':True,'expires_at':end}):
            a='\n'.join(f.subscription(self.a,self.now));b='\n'.join(f.subscription(self.b,self.now))
        self.assertIn('Verified Paystack payment plan: monthly',a);self.assertNotIn(p.external_reference,a);self.assertIn('No current matched live provider receipt',b)
