"""Synthetic ORM coverage; no real provider traffic or activation."""
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from cwic.models import DomainEvent,JournalEntry
from .models import StudentUser,CommerceReceiptM01
from . import campaign_checkout_r66 as checkout
from . import opay_commercial_live_m51a as commercial
from .opay_contract_m51a import OPayContractError,PaymentStatus

@override_settings(DEBUG=False,CW_OPAY_LIVE_ENABLED=True,CW_OPAY_LIVE_MERCHANT_ID='12345',CW_OPAY_LIVE_SECRET='synthetic',CW_OPAY_LIVE_CALLBACK='https://example.invalid/billing/opay/webhook/')
class OPayCommercialLive(TestCase):
    def setUp(self):
        self.user=StudentUser.objects.create_user(email='r287@example.test',password='SyntheticOnly!',email_verified=True)
        self.other=StudentUser.objects.create_user(email='r287-other@example.test',password='SyntheticOnly!',email_verified=True)
        self.cid='a'*32
        self.c=SimpleNamespace(payload={'identity':self.cid,'partner':str(self.user.pk),'terms':{'kind':'listing'},'state':'approved','ends_at':(timezone.now()+timedelta(days=1)).isoformat()})
        self.invoice=SimpleNamespace(pk=7,payload={'campaign':self.cid,'partner':str(self.user.pk),'total_kobo':700000,'route':'direct'})
        for path,value in [('accounts.campaign_checkout_r66.billing',(self.c,self.invoice)),('accounts.opay_commercial_live_m51a.available',True),('accounts.campaigns_r64.partner',SimpleNamespace(payload={'state':'approved'})),('accounts.campaigns_r64.funding',(False,0,0)),('accounts.remote_enforcement_m11_r36.pending_required',False),('accounts.commercial_availability_m27c.require_sale',None),('accounts.university_ad_pricing_m27a.require_sellable',None)]:
            p=patch(path,return_value=value);p.start();self.addCleanup(p.stop)
    def create(self,q,*args,**kwargs):
        return PaymentStatus(q.reference,'1234567',q.amount_kobo,'PENDING',False),{}
    def start(self):
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch.object(commercial.LiveClient,'create',side_effect=self.create):commercial.start(self.user,self.cid,'transfer')
        return CommerceReceiptM01.objects.get(user=self.user,provider='opay',sandbox=False)
    def test_contract_gate_prevents_reservation(self):
        with self.assertRaises(OPayContractError):commercial.start(self.user,self.cid,'transfer')
        self.assertIsNone(checkout.intent(self.cid))
    def test_uncertain_creation_blocks_replacement(self):
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch.object(commercial.LiveClient,'create',side_effect=OPayContractError('synthetic timeout')) as remote:
            with self.assertRaises(OPayContractError):commercial.start(self.user,self.cid,'transfer')
            with self.assertRaises(OPayContractError):commercial.start(self.user,self.cid,'wallet')
            self.assertEqual(remote.call_count,1)
        self.assertTrue(checkout.provider_hold(self.cid))
    def test_success_cannot_post_bank_or_entitlement(self):
        row=self.start();before=JournalEntry.objects.count()
        CommerceReceiptM01.objects.filter(pk=row.pk).update(checked_at=timezone.now()-timedelta(minutes=6))
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch.object(commercial.LiveClient,'status',return_value=PaymentStatus(row.reference,'1234567',700000,'SUCCESS',False)):
            self.assertEqual(checkout.confirm(self.user,self.cid),'verified')
        row.refresh_from_db();self.assertEqual(row.state,'verified');self.assertIsNone(row.payment_id)
        self.assertEqual(JournalEntry.objects.count(),before);self.assertTrue(checkout.provider_hold(self.cid))
        with self.assertRaises(ValueError):checkout.settlement_data(self.invoice)
    def test_foreign_actor_rejected_before_lookup(self):
        self.start()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch.object(commercial.LiveClient,'status') as remote:
            with self.assertRaises(PermissionError):checkout.confirm(self.other,self.cid)
            remote.assert_not_called()
    def test_bank_credit_contract_gate(self):
        from .opay_bank_m51a import fund,KIND
        before=JournalEntry.objects.count()
        with self.assertRaises(OPayContractError):
            fund(self.user,self.cid,1,1,'a'*64,'b'*64,'1234567',700000,10000,690000,timezone.now(),True)
        self.assertFalse(DomainEvent.objects.filter(kind=KIND).exists())
        self.assertEqual(JournalEntry.objects.count(),before)
    def test_bank_credit_without_review_evidence_rejected(self):
        from .opay_bank_m51a import KIND
        self.start()
        before=JournalEntry.objects.count()
        with self.assertRaises(DomainEvent.DoesNotExist):checkout.settlement_data(self.invoice,allow_opay=True)
        self.assertFalse(DomainEvent.objects.filter(kind=KIND).exists())
        self.assertEqual(JournalEntry.objects.count(),before)
