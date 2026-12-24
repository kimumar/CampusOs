"""Synthetic native checks for zero-source identity, no external payment calls."""
import hashlib
from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from cwic.models import FinanceAttachment, DomainEvent, BankMovement055m, JournalLine
from cwic.services import post_journal, record_event
from .models import StudentUser
from .campaign_settlement_r67 import BATCH
from .commercial_advance_r66 import ADVANCE
from .m15_receipt_r87 import receipt_context, zero_key
from .grouped_m15_r72 import clearing_lines

class NonbankReceiptNativeR87(TestCase):
    def setUp(self):
        owner=StudentUser.objects.create_superuser('owner-r87@example.test','synthetic-secret!')
        content=b'R87 synthetic provider offset; not real money';digest=hashlib.sha256(content).hexdigest()
        FinanceAttachment.objects.create(sha256=digest,content=content,content_type='text/plain',size=len(content),uploaded_by=owner)
        self.at=timezone.now()-timedelta(minutes=2)
        self.batch=record_event(key='r77-zero-clearing:77',kind=BATCH,payload={'zero_clearing':True,'movement':None,'occurred_at':self.at.isoformat(),'evidence':digest})
        key=zero_key(123,self.batch.pk)
        self.journal=post_journal(reference=key,occurred_at=self.at,description='Synthetic M15 non-bank receipt',lines=clearing_lines(1000,10))
        self.event=record_event(key=key,kind=ADVANCE,payload={'agreement':123,'statement':None,'movement':None,'zero_batch':self.batch.pk,'batch':self.batch.pk,'receipt_at':self.at.isoformat(),'evidence':digest,'amount_kobo':1000,'provider_fee':10,'allocation_journal':self.journal.pk})
    def test_nonbank_source_and_journal_tamper(self):
        context=receipt_context(self.event)
        self.assertEqual(context.occurred_at,self.at);self.assertIsNone(context.pk)
        self.assertFalse(BankMovement055m.objects.exists());self.assertFalse(JournalLine.objects.filter(account='bank').exists())
        JournalLine.objects.filter(entry=self.journal,account='provider_clearing').update(debit_kobo=989)
        with self.assertRaises(ValueError):receipt_context(self.event)
    def test_mixed_and_missing_sources_rejected(self):
        self.event.payload['statement']=42
        with self.assertRaises(ValueError):receipt_context(self.event)
        self.event.payload['statement']=None;self.event.payload['zero_batch']=None
        with self.assertRaises(ValueError):receipt_context(self.event)
