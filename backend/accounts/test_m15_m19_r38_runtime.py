"""Synthetic native regression only; no external provider or bank operation."""
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from .models import StudentUser,StudentWithdrawalM01
from . import test_sponsorship_m05_runtime as fixtures
from .sponsorship_m05 import fund,allocate,revoke_agreement
from .sponsorship_accounting_r38 import recognize,consumed_refund,balances
from cwic.models import BankStatementLine,DomainEvent

@override_settings(CW_TRUST_ENABLED=False,CW_M15_SPONSOR_INSTALLMENTS_ENABLED=True)
class DeliveredServiceTests(fixtures.SponsorshipRuntimeM05):
    @patch('accounts.sponsorship_m05.enabled',return_value=True)
    def test_recognition_and_refund_replay(self,_):
        a=fund(self.owner,self.agreement.pk,self.line.pk,self.bank);allocate(self.owner,a.pk,self.student.pk);revoke_agreement(self.owner,a.pk)
        evidence=self.evidence(b'actual delivery fixture');reason='Reviewed signed delivery amount'
        with self.assertRaises(ValueError):recognize(self.owner,a.pk,75001,evidence,reason,True)
        e=recognize(self.owner,a.pk,75000,evidence,reason,True)
        self.assertEqual(recognize(self.owner,a.pk,75000,evidence,reason,True).pk,e.pk)
        refund=self.evidence(b'actual debit fixture');line=BankStatementLine.objects.create(fingerprint=refund,bank_reference='r38-refund',occurred_at=timezone.now(),signed_kobo=-20000,imported_by=self.owner)
        d=consumed_refund(self.owner,a.pk,line.pk,refund,'Reviewed signed consumed refund',True)
        self.assertEqual(consumed_refund(self.owner,a.pk,line.pk,refund,'Reviewed signed consumed refund',True).pk,d.pk)
        self.assertEqual(balances(a),(75000,20000))

    @patch('accounts.sponsorship_m05.enabled',return_value=True)
    def test_consumed_refund_then_remaining_recognition(self,_):
        a=fund(self.owner,self.agreement.pk,self.line.pk,self.bank);allocate(self.owner,a.pk,self.student.pk);revoke_agreement(self.owner,a.pk)
        recognize(self.owner,a.pk,30000,self.evidence(b'first service evidence'),'First signed delivery amount',True)
        refund=self.evidence(b'partial debit evidence');line=BankStatementLine.objects.create(fingerprint=refund,bank_reference='r42-refund',occurred_at=timezone.now(),signed_kobo=-20000,imported_by=self.owner)
        consumed_refund(self.owner,a.pk,line.pk,refund,'Reviewed signed consumed refund',True)
        recognize(self.owner,a.pk,45000,self.evidence(b'remaining service evidence'),'Remaining signed delivery amount',True)
        self.assertEqual(balances(a),(75000,20000))
        with self.assertRaises(ValueError):recognize(self.owner,a.pk,1,self.evidence(b'excess service evidence'),'Excess signed delivery amount',True)

@override_settings(CW_TRUST_ENABLED=False,CW_STUDENT_WITHDRAWALS_ENABLED=False)
class FinancialAuthorizationTests(TestCase):
    def test_scope_and_denied_mutation(self):
        a=StudentUser.objects.create_user(email='r38-a@example.invalid',email_verified=True)
        b=StudentUser.objects.create_user(email='r38-b@example.invalid',email_verified=True)
        c=APIClient();p='/api/v1/auth/commerce/policy-revision/'
        self.assertIn(c.get(p).status_code,(401,403))
        c.force_authenticate(a);self.assertEqual(c.get(p).json()['account_id'],str(a.pk))
        c.force_authenticate(b);self.assertEqual(c.get(p).json()['account_id'],str(b.pk))
        r=c.post('/api/v1/auth/commerce/withdrawals/',{'amount_kobo':-1,'request_key':'fixture','referrer_id':str(a.pk)},format='json')
        self.assertIn(r.status_code,(400,403));self.assertFalse(StudentWithdrawalM01.objects.exists())

from django.db import connection,transaction,connections
from django.test import TransactionTestCase
from unittest import skipUnless
import threading

class FinancialLockConcurrencyTests(TransactionTestCase):
    def test_shared_writer_lock_serializes_two_transactions(self):
        if connection.vendor!='postgresql':self.skipTest('PostgreSQL row-lock acceptance requires PostgreSQL')
        from .models import CampusBusinessSettings
        from .commercial_collection_m15 import lock
        CampusBusinessSettings.current()
        held=threading.Event();attempted=threading.Event();release=threading.Event();acquired=threading.Event();errors=[]
        def first():
            try:
                with transaction.atomic():
                    lock();held.set()
                    if not release.wait(10):raise RuntimeError('Fixture lock release timed out')
            except Exception as e:errors.append(e)
            finally:connections.close_all()
        def second():
            try:
                if not held.wait(10):raise RuntimeError('Fixture lock not acquired')
                with transaction.atomic():
                    attempted.set();lock();acquired.set()
            except Exception as e:errors.append(e)
            finally:connections.close_all()
        a=threading.Thread(target=first);b=threading.Thread(target=second);a.start();b.start()
        try:
            self.assertTrue(attempted.wait(10));self.assertFalse(acquired.wait(.2))
        finally:
            release.set();a.join(15);b.join(15)
        self.assertFalse(a.is_alive() or b.is_alive());self.assertFalse(errors);self.assertTrue(acquired.is_set())
