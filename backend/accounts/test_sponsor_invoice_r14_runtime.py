"""Disposable ORM acceptance only. No actual payment or provider call."""
import hashlib
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from cwic.models import University,FinanceAttachment,BankStatementLine,DomainEvent
from .models import StudentUser
from .sponsorship_m05 import register,create_agreement,fund,revoke_agreement
from .invoices_m15_r12 import issue,projection,void
from .sponsor_invoice_r14 import receive,credit_note

@override_settings(CW_TRUST_ENABLED=False,CW_M15_SPONSOR_INSTALLMENTS_ENABLED=True)
class InstallmentRuntime(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser('r14-owner@example.invalid')
        uni=University.objects.create(code='r14-u',name='Fixture university')
        sponsor=register(self.owner,'Synthetic sponsor','R14-sponsor')
        self.a=create_agreement(self.owner,sponsor.pk,uni.pk,'R14-agreement',2,50000,self.evidence(b'fixture-contract'))
        self.invoice=issue(self.owner,self.a.pk,timezone.now()+timedelta(days=2))
    def evidence(self,content):
        d=hashlib.sha256(content).hexdigest();FinanceAttachment.objects.create(sha256=d,content=content,content_type='text/plain',size=len(content),uploaded_by=self.owner);return d
    def bank(self,n,tag):
        d=self.evidence(tag.encode());row=BankStatementLine.objects.create(fingerprint=d,bank_reference=tag,occurred_at=timezone.now(),signed_kobo=n,imported_by=self.owner);return row.pk,d
    @patch('accounts.sponsorship_m05.enabled',return_value=True)
    def test_partial_full_and_credit_note(self,_):
        first=self.bank(40000,'r14-first');receive(self.owner,self.a.pk,*first)
        self.a.refresh_from_db();self.assertEqual(self.a.state,'draft');self.assertIsNone(self.a.movement_id)
        self.assertEqual(projection(self.invoice)['outstanding_kobo'],60000)
        with self.assertRaises(ValueError):void(self.owner,self.a.pk,'no void after funds')
        with self.assertRaises(ValueError):receive(self.owner,self.a.pk,*first)
        second=self.bank(60000,'r14-second')
        with self.assertRaises(ValueError):fund(self.owner,self.a.pk,*second)
        receive(self.owner,self.a.pk,*second);self.a.refresh_from_db();self.assertEqual(self.a.state,'active')
        revoke_agreement(self.owner,self.a.pk)
        note=credit_note(self.owner,self.a.pk,*self.bank(-50000,'r14-return'),'Independent fixture return')
        self.assertEqual(note.payload['amount_kobo'],50000);self.assertEqual(projection(self.invoice)['returned_kobo'],50000)
        with self.assertRaises(ValueError):credit_note(self.owner,self.a.pk,*self.bank(-50001,'r14-over'),'Independent fixture return')

    @patch('accounts.sponsorship_m05.enabled',return_value=True)
    def test_return_projection_rejects_tampered_journal(self,_):
        from cwic.models import JournalLine
        from .sponsor_invoice_r14 import returned
        receive(self.owner,self.a.pk,*self.bank(100000,'r42-funding'))
        revoke_agreement(self.owner,self.a.pk)
        note=credit_note(self.owner,self.a.pk,*self.bank(-50000,'r42-return'),'Independent fixture return')
        self.assertEqual(returned(self.a),50000)
        JournalLine.objects.filter(entry__reference=note.key,account='bank').update(credit_kobo=49999)
        with self.assertRaises(ValueError):projection(self.invoice)
