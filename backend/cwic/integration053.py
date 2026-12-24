from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from accounts.models import SubscriptionPayment
from .finance052 import post_verified_payment
from .finance053 import match_settlement,record_expense,financial_report
from .models import BankSettlement,JournalEntry,FinanceAttachment,OpportunitySource,Opportunity,University,Department,AcademicUnit,AcademicMembership,Announcement
from .evidence053 import capture
from .discovery_service053 import discover
from unittest.mock import patch

class FinanceTests053(TestCase):
    def setUp(self):
        model=get_user_model(); self.owner=model.objects.create_user(email='owner053@example.test',password='TestOnly!053',is_superuser=True,is_staff=True,email_verified=True)
        self.student=model.objects.create_user(email='student053@example.test',password='TestOnly!053',email_verified=True)
        now=timezone.now(); self.when=now-timedelta(minutes=1)
        self.p=SubscriptionPayment.objects.create(user=self.student,plan='monthly',external_reference='test-payment053',amount_ngn=1000,verified=True,verified_at=self.when)
        post_verified_payment(self.p)
    def match(self,**kw):
        digest=capture(self.owner,SimpleUploadedFile('settlement.pdf',b'%PDF-1.4\nsynthetic settlement'))
        args=dict(actor=self.owner,reference='settlement053',bank_reference='bank053',settled_at=self.when,gross=100000,fee=1500,net=98500,evidence=digest,payment_refs=[self.p.external_reference]);args.update(kw)
        return match_settlement(**args)
    def test_idempotence_and_overlap(self):
        first=self.match();self.assertEqual(first.pk,self.match().pk);self.assertEqual(BankSettlement.objects.count(),1)
        with self.assertRaises(ValueError):self.match(reference='another',bank_reference='another')
        with self.assertRaises(ValueError):self.match(net=99000)
        self.assertEqual(JournalEntry.objects.filter(reference__startswith='bank-settlement:').count(),1)
    def test_evidence_and_expense(self):
        digest=capture(self.owner,SimpleUploadedFile('receipt.pdf',b'%PDF-1.4\nsynthetic'))
        self.assertEqual(digest,capture(self.owner,SimpleUploadedFile('other.pdf',b'%PDF-1.4\nsynthetic')))
        self.assertEqual(FinanceAttachment.objects.count(),1)
        with self.assertRaises(ValueError):capture(self.owner,SimpleUploadedFile('bad.html',b'<html>'))
        record_expense(actor=self.owner,reference='expense053',supplier='Test supplier',account='hosting_expense',amount=10000,paid_at=self.when,evidence=digest)
        result=financial_report(self.when-timedelta(days=1),timezone.now()+timedelta(seconds=1))
        self.assertTrue(result['period']['balanced']);self.assertEqual(result['period']['expenses_kobo'],10000)
        with self.assertRaises(PermissionError):record_expense(actor=self.student,reference='x',supplier='x',account='hosting_expense',amount=1,paid_at=self.when,evidence=digest)

class DiscoveryTests053(TestCase):
    def test_due_import_is_unpublished(self):
        s=OpportunitySource.objects.create(name='Test source',feed_url='https://uni.example/rss',allowed_hosts=['uni.example'],approved=True,next_due=timezone.now())
        row=dict(title='Scholarship',source_url='https://uni.example/fund',evidence='Official candidate',category='scholarship',deadline=None)
        with patch('cwic.discovery_service053.fetch_feed',return_value=[row]):
            self.assertEqual(discover()['new'],1);self.assertEqual(discover()['processed'],0)
        self.assertFalse(Opportunity.objects.get().published);s.refresh_from_db();self.assertEqual(s.discovered,1)

class InboxTests053(TestCase):
    def test_cross_scope_denied(self):
        user=get_user_model().objects.create_user(email='inbox053@example.test',password='TestOnly!053',email_verified=True)
        a=University.objects.create(code='a',name='A');b=University.objects.create(code='b',name='B');dept=Department.objects.create(code='me',name='Mechanical')
        unit=AcademicUnit.objects.create(university=a,department=dept,faculty='Engineering');AcademicMembership.objects.create(user=user,unit=unit,level='300',verified=True)
        expiry=timezone.now()+timedelta(days=1)
        good=Announcement.objects.create(university=a,unit=unit,level='300',publisher=user,title='Correct',body='ok',expires_at=expiry)
        Announcement.objects.create(university=a,unit=unit,level='400',publisher=user,title='Wrong level',body='denied',expires_at=expiry)
        Announcement.objects.create(university=b,publisher=user,title='Wrong university',body='denied',expires_at=expiry)
        c=APIClient();c.force_authenticate(user=user);r=c.get('/api/v1/cwic/inbox/');self.assertEqual(r.status_code,200);self.assertEqual([x['key'] for x in r.data['results']],[f'connect:{good.pk}'])
