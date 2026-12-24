"""Synthetic isolated-runtime tests; no actual OPay call or installation."""
import hashlib
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from cwic.models import DomainEvent,FinanceAttachment,BankStatementLine,JournalEntry,University
from .models import StudentUser,CommerceReceiptM01,SubscriptionPayment
from .sponsorship_m05 import register,create_agreement,fund as generic_fund
from .invoices_m15_r12 import issue,projection
from .opay_contract_m51a import PaymentStatus,OPayContractError
from . import opay_sponsor_m51a as svc

@override_settings(DEBUG=False,CW_OPAY_LIVE_ENABLED=True,CW_OPAY_LIVE_MERCHANT_ID='12345',CW_OPAY_LIVE_SECRET='synthetic',CW_OPAY_LIVE_CALLBACK='https://example.invalid/billing/opay/webhook/')
class SponsorshipOPay(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='r294-owner@example.test',password='SyntheticOnly!')
        self.uni=University.objects.create(code='r294-u',name='Synthetic University')
        self.sponsor=register(self.owner,'Synthetic sponsor','r294-sponsor')
        self.a=create_agreement(self.owner,self.sponsor.pk,self.uni.pk,'r294-agreement',1,75000,self.evidence(b'contract'))
        self.invoice=issue(self.owner,self.a.pk,timezone.now()+timedelta(days=1))
        for path in ('accounts.sponsorship_m05.enabled','accounts.opay_sponsor_m51a.available'):
            p=patch(path,return_value=True);p.start();self.addCleanup(p.stop)
    def evidence(self,b):
        d=hashlib.sha256(b).hexdigest();FinanceAttachment.objects.create(sha256=d,content=b,content_type='text/plain',size=len(b),uploaded_by=self.owner);return d
    def start(self):
        def create(q,*a,**kw):return PaymentStatus(q.reference,'1234567',q.amount_kobo,'PENDING',False),{}
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch.object(svc.LiveClient,'create',side_effect=create):svc.start(self.owner,self.a.pk,'transfer',lambda:None)
        return CommerceReceiptM01.objects.get(user=self.owner,provider='opay')
    def verified(self):
        r=self.start();CommerceReceiptM01.objects.filter(pk=r.pk).update(checked_at=timezone.now()-timedelta(minutes=10))
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch.object(svc.LiveClient,'status',return_value=PaymentStatus(r.reference,'1234567',75000,'SUCCESS',False)):
            self.assertEqual(svc.reconcile(self.a.pk,actor=self.owner,authorize_commit=lambda:None),'verified')
        return r
    def bank(self):
        paid=timezone.now();bank=self.evidence(b'bank');report=self.evidence(b'provider');line=BankStatementLine.objects.create(fingerprint=bank,bank_reference='r294-bank',occurred_at=timezone.now(),signed_kobo=74000,imported_by=self.owner)
        return (self.owner,self.a.pk,line.pk,'1234567',75000,1000,74000,paid,report,bank,True)
    def test_disabled_contract(self):
        with self.assertRaises(OPayContractError):svc.start(self.owner,self.a.pk,'transfer',lambda:None)
        self.assertIsNone(svc.intent(self.a))
    def test_uncertain_reservation(self):
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch.object(svc.LiveClient,'create',side_effect=OPayContractError('synthetic')) as remote:
            for i in range(2):
                with self.assertRaises(OPayContractError):svc.start(self.owner,self.a.pk,'transfer',lambda:None)
            self.assertEqual(remote.call_count,1)
    def test_success_is_not_funding(self):
        self.verified();self.a.refresh_from_db();self.assertIsNone(self.a.movement_id);self.assertEqual(self.a.state,'draft');self.assertFalse(SubscriptionPayment.objects.exists())
        args=self.bank()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),self.assertRaises(ValueError):generic_fund(self.owner,self.a.pk,args[2],args[9])
    def test_full_net_bank_credit_and_replay(self):
        self.verified();args=self.bank()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            a=svc.fund(*args);self.assertEqual(svc.fund(*args).pk,a.pk)
            self.assertEqual(projection(self.invoice)['funded_kobo'],75000)
        self.assertEqual(a.state,'active');self.assertEqual(JournalEntry.objects.filter(reference=f'sponsorship-funding:{a.pk}').count(),1)
    def test_adverse_receipt_blocks_credit(self):
        r=self.verified();CommerceReceiptM01.objects.filter(pk=r.pk).update(state='review')
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),self.assertRaises(ValueError):svc.fund(*self.bank())
    def test_failed_writer_rolls_back_credit(self):
        self.verified();args=self.bank()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('accounts.sponsorship_m05.fund',side_effect=ValueError('synthetic failure')),self.assertRaises(ValueError):svc.fund(*args)
        self.assertFalse(DomainEvent.objects.filter(kind=svc.CREDIT).exists())
    def test_adverse_after_funding_blocks_new_delivery(self):
        r=self.verified();args=self.bank()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            a=svc.fund(*args)
            CommerceReceiptM01.objects.filter(pk=r.pk).update(state='review')
            with self.assertRaises(ValueError):svc.require_delivery(a)
            with self.assertRaises(ValueError):svc.block_generic_return(a)
            self.assertEqual(projection(self.invoice)['funded_kobo'],75000)

    def reversal_fixture(self):
        from .sponsorship_m05 import revoke_agreement
        self.verified()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            a=svc.fund(*self.bank())
        revoke_agreement(self.owner,a.pk)
        report=self.evidence(b'final-case');bank=self.evidence(b'final-bank-debit');occurred=timezone.now()
        line=BankStatementLine.objects.create(fingerprint=bank,bank_reference='r295-debit',occurred_at=timezone.now(),signed_kobo=-75000,imported_by=self.owner)
        return a,(self.owner,a.pk,line.pk,'r295-final','refund','unused',75000,occurred,report,bank,'Reviewed independent final refund',True)

    def test_sponsor_reversal_gate_disabled(self):
        from .opay_sponsor_reversal_m51a import post,KIND
        a,args=self.reversal_fixture()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),self.assertRaises(ValueError):post(*args)
        self.assertFalse(DomainEvent.objects.filter(kind=KIND).exists())

    @override_settings(CW_M15_SPONSOR_INSTALLMENTS_ENABLED=True)
    def test_reviewed_unused_reversal_and_replay(self):
        from .opay_sponsor_reversal_m51a import post,KIND
        from .sponsor_invoice_r14 import returned
        a,args=self.reversal_fixture()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('accounts.opay_reversal_m51a.FINAL_REVERSAL_CONTRACT_ACCEPTED',True):
            e=post(*args);self.assertEqual(post(*args).pk,e.pk);self.assertEqual(returned(a),75000)
        self.assertEqual(DomainEvent.objects.filter(kind=KIND).count(),1)
        self.assertEqual(CommerceReceiptM01.objects.get(provider='opay').state,'review')
        self.assertEqual(returned(a),75000) # historical readback without enabled gates

    @override_settings(CW_M15_SPONSOR_INSTALLMENTS_ENABLED=True)
    def test_consumed_reversal_and_exact_historical_balance(self):
        from .opay_sponsor_reversal_m51a import post
        from .sponsorship_accounting_r38 import recognize,balances
        from .models import SponsoredSeatM05
        a,args=self.reversal_fixture()
        # A synthetic historical seat proves the existing recognition cap;
        # no active student grant is created by this test.
        SponsoredSeatM05.objects.create(agreement=a,allocated_by=self.owner,revoked_at=timezone.now())
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            recognize(self.owner,a.pk,75000,self.evidence(b'delivery'),'Reviewed consumed service',True)
            with patch('accounts.opay_reversal_m51a.FINAL_REVERSAL_CONTRACT_ACCEPTED',True):
                post(*args[:5],'consumed',*args[6:]);self.assertEqual(balances(a),(75000,75000))
        self.assertEqual(balances(a),(75000,75000))

    @override_settings(CW_M15_SPONSOR_INSTALLMENTS_ENABLED=True)
    def test_generic_return_cannot_bypass_final_case(self):
        from .sponsor_invoice_r14 import credit_note
        a,args=self.reversal_fixture()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('accounts.opay_reversal_m51a.FINAL_REVERSAL_CONTRACT_ACCEPTED',True),self.assertRaises(ValueError):
            credit_note(self.owner,a.pk,args[2],args[9],args[10])

    @override_settings(CW_M15_SPONSOR_INSTALLMENTS_ENABLED=True)
    def test_sponsor_reversal_atomic_failure(self):
        from .opay_sponsor_reversal_m51a import post,KIND
        a,args=self.reversal_fixture()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('accounts.opay_reversal_m51a.FINAL_REVERSAL_CONTRACT_ACCEPTED',True),patch('accounts.sponsor_invoice_r14.credit_note',side_effect=ValueError('synthetic failure')),self.assertRaises(ValueError):post(*args)
        self.assertFalse(DomainEvent.objects.filter(kind=KIND).exists())
        self.assertEqual(CommerceReceiptM01.objects.get(provider='opay').state,'verified')

class ProviderSwitchAndReminder(TestCase):
    def setUp(self):
        self.u=StudentUser.objects.create_user(email='r294-student@example.test',password='SyntheticOnly!',email_verified=True)
    def test_commercial_receipt_is_not_subscription(self):
        from .commercial_m01 import unresolved_unlinked_opay
        from .campaign_checkout_r66 import INTENT
        from cwic.services import record_event
        ref='opay_'+'a'*32
        CommerceReceiptM01.objects.create(user=self.u,provider='opay',sandbox=False,reference=ref,amount_kobo=700000,state='verified')
        self.assertTrue(unresolved_unlinked_opay(self.u))
        record_event(key='r294-switch-fixture',kind=INTENT,payload={'provider':'opay','environment':'live','reference':ref,'account':str(self.u.pk),'amount_kobo':700000,'campaign':'fixture','invoice':1,'route':'direct'})
        self.assertFalse(unresolved_unlinked_opay(self.u))
    def test_live_opay_only_reminder_gate(self):
        from .renewal_rules056 import reminder_purchase_ready
        quote={'paystack_ready':False,'intro_enabled':False,'intro_ngn':300,'monthly_ngn':700}
        with patch('accounts.commercial_m01.pending_checkout',return_value=False),patch('accounts.opay_live_m51a.available',return_value=True) as check:
            self.assertTrue(reminder_purchase_ready(self.u,quote));check.assert_called_once_with(self.u,70000)
        with patch('accounts.commercial_m01.pending_checkout',return_value=True),patch('accounts.opay_live_m51a.available',return_value=True) as check:
            self.assertFalse(reminder_purchase_ready(self.u,quote));check.assert_not_called()
