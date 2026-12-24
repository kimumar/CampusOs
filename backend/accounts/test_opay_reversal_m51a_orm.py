"""Staged synthetic ORM tests; provider and final contract gates patched only here."""
from datetime import timedelta
import hashlib
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from cwic.models import FinanceAttachment,PaymentReversal055k,DomainEvent
from cwic.services import post_journal,record_event
from cwic.finance055k import record_reversal
from .models import StudentUser,SubscriptionPayment,CommerceReceiptM01
from . import opay_live_m51a as live,opay_reversal_m51a as reversal
from .opay_contract_m51a import Quote

@override_settings(CW_TRUST_ENABLED=False,CW_OWNER_MFA_REQUIRED=False)
class OPayFinalReversal(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='opay-reversal-owner@example.test',password='SyntheticOnly!')
        self.user=StudentUser.objects.create_user(email='opay-reversal-student@example.test',password='SyntheticOnly!',email_verified=True)
        self.now=timezone.now()-timedelta(minutes=5)
        ref='opay_'+'b'*32
        self.p=SubscriptionPayment.objects.create(user=self.user,plan='monthly',external_reference=ref,amount_ngn=700,quoted_amount_ngn=700,pricing_basis='standard',verified=True,verified_at=self.now,service_starts_at=self.now,service_ends_at=self.now+timedelta(days=30))
        self.user.paid_until=self.p.service_ends_at;self.user.save(update_fields=['paid_until'])
        self.row=CommerceReceiptM01.objects.create(user=self.user,payment=self.p,provider='opay',sandbox=False,reference=ref,amount_kobo=70000,state='review',expires_at=self.p.service_ends_at)
        q=Quote(ref,70000,str(self.user.pk),'transfer');b=live.reservation_payload(self.p,q,'12345')
        record_event(key='opay-live-reservation:'+ref,kind=live.RESERVATION,payload=b)
        live._claim(q,b,'1234567');record_event(key='opay-live-success:'+ref,kind=live.SUCCESS,payload={**b,'order':'1234567','status':'SUCCESS','voided':False})
        post_journal(reference=f'receipt:{self.p.pk}',occurred_at=self.now,description='Synthetic verified payment',lines=[('provider_clearing',70000,0),('deferred_revenue',0,70000)])
        self.digests=[]
        for raw in (b'%PDF-final-provider-case',b'%PDF-independent-clearing'):
            d=hashlib.sha256(raw).hexdigest();FinanceAttachment.objects.create(sha256=d,content=raw,content_type='application/pdf',size=len(raw),uploaded_by=self.owner);self.digests.append(d)
        self.kw=dict(actor=self.owner,payment_reference=ref,case_id='synthetic-case',kind='refund',amount=10000,occurred_at=self.now+timedelta(minutes=1),report_digest=self.digests[0],clearing_digest=self.digests[1],attested=True)
    def test_gates_fail_closed(self):
        with self.assertRaises(ValueError):reversal.record_reviewed(**self.kw)
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            with self.assertRaises(ValueError):reversal.record_reviewed(**self.kw)
        self.assertFalse(PaymentReversal055k.objects.filter(payment=self.p).exists())
    def test_generic_writer_cannot_bypass_final_proof(self):
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch.object(reversal,'FINAL_REVERSAL_CONTRACT_ACCEPTED',True):
            with self.assertRaises(ValueError):record_reversal(actor=self.owner,payment_reference=self.p.external_reference,reference='arbitrary',kind='refund',amount=10000,occurred_at=self.kw['occurred_at'],evidence=self.digests[0])
    def test_post_and_replay_same_case(self):
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch.object(reversal,'FINAL_REVERSAL_CONTRACT_ACCEPTED',True):
            first=reversal.record_reviewed(**self.kw);second=reversal.record_reviewed(**self.kw)
            self.assertEqual(first.pk,second.pk)
            with self.assertRaises(ValueError):reversal.record_reviewed(**{**self.kw,'amount':10001})
        self.assertEqual(PaymentReversal055k.objects.filter(payment=self.p).count(),1)
    def test_writer_failure_rolls_back_evidence(self):
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch.object(reversal,'FINAL_REVERSAL_CONTRACT_ACCEPTED',True),patch('cwic.finance055k.record_reversal',side_effect=ValueError('Synthetic failure')):
            with self.assertRaises(ValueError):reversal.record_reviewed(**self.kw)
        self.assertFalse(DomainEvent.objects.filter(kind=reversal.KIND).exists())
    def test_sandbox_receipt_rejected(self):
        self.row.sandbox=True;self.row.save(update_fields=['sandbox'])
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch.object(reversal,'FINAL_REVERSAL_CONTRACT_ACCEPTED',True):
            with self.assertRaises(ValueError):reversal.record_reviewed(**self.kw)
