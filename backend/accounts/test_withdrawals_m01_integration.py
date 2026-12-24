import uuid
from unittest.mock import patch
from django.db import IntegrityError,transaction
from django.test import TestCase,override_settings
from .models import StudentUser,StudentWithdrawalM01
from .withdrawals_m01 import request_withdrawal,review,wallet

@override_settings(CW_PAYOUT_DESTINATION_KEY='synthetic-destination-key-for-tests-only')
class WithdrawalIntegration(TestCase):
    def setUp(self):
        self.student=StudentUser.objects.create_user(email='wallet@example.test',email_verified=True)
        self.owner=StudentUser.objects.create_user(email='owner-wallet@example.test',email_verified=True,is_staff=True,is_superuser=True)
    def test_database_minimum(self):
        with self.assertRaises(IntegrityError),transaction.atomic():
            StudentWithdrawalM01.objects.create(referrer=self.student,amount_kobo=99999,request_key=uuid.uuid4())
    def test_disabled_is_default(self):
        with patch('accounts.withdrawals_m01.enabled',return_value=False),self.assertRaises(ValueError):request_withdrawal(self.student,100000,str(uuid.uuid4()),'058','1234567890')
    def test_no_balance(self):
        self.assertEqual(wallet(self.student)['available_kobo'],0)
        with patch('accounts.withdrawals_m01.enabled',return_value=True),self.assertRaises(ValueError):request_withdrawal(self.student,100000,str(uuid.uuid4()),'058','1234567890')
    def test_reservation_idempotency_and_cancel(self):
        key=str(uuid.uuid4())
        with patch('accounts.withdrawals_m01.enabled',return_value=True),patch('accounts.withdrawals_m01.wallet',return_value={'available_kobo':100000,'qualified_kobo':100000,'paid_kobo':0}):
            row=request_withdrawal(self.student,100000,key,'058','1234567890')
            self.assertEqual(request_withdrawal(self.student,100000,key,'058','1234567890').pk,row.pk)
            with self.assertRaises(ValueError):request_withdrawal(self.student,100000,str(uuid.uuid4()),'058','1234567890')
            with self.assertRaises(ValueError):review(self.owner,row.pk,'approve',True,bank_code='058',account_number='1234567891',destination_evidence='a'*64)
            with patch('accounts.withdrawals_m01.verified_destination'):
                review(self.owner,row.pk,'approve',True,bank_code='058',account_number='1234567890',destination_evidence='a'*64)
            review(self.owner,row.pk,'cancel',True)
        row.refresh_from_db();self.assertEqual(row.state,'cancelled')

from django.test import TransactionTestCase

@override_settings(CW_PAYOUT_DESTINATION_KEY='synthetic-destination-key-for-tests-only')
class ConcurrentWithdrawalM45A(TransactionTestCase):
    def test_two_distinct_requests_cannot_reserve_same_wallet(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import connection,close_old_connections
        from .models import CampusBusinessSettings
        if connection.vendor!='postgresql':self.skipTest('PostgreSQL row locking required')
        student=StudentUser.objects.create_user(email='concurrent-wallet-m45a@example.test',email_verified=True)
        CampusBusinessSettings.current()
        barrier=Barrier(2)
        keys=[str(uuid.uuid4()),str(uuid.uuid4())]
        def worker(key):
            close_old_connections()
            try:
                barrier.wait(timeout=15)
                try:return request_withdrawal(student,100000,key,'058','1234567890').pk
                except ValueError as exc:
                    if 'existing withdrawal' not in str(exc):raise
                    return None
            finally:close_old_connections()
        # Isolate the request reservation boundary; full ledger allocation is
        # exercised by financial-core integration tests, not this fixture.
        with patch('accounts.withdrawals_m01.enabled',return_value=True),patch('accounts.withdrawals_m01.wallet',return_value={'available_kobo':100000,'qualified_kobo':100000,'paid_kobo':0}),patch('accounts.financial_core_m14.allocate_withdrawal_sources'):
            with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(worker,keys))
            self.assertEqual(sum(r is not None for r in results),1)
            self.assertEqual(StudentWithdrawalM01.objects.filter(referrer=student).count(),1)
            index=next(i for i,r in enumerate(results) if r is not None)
            self.assertEqual(request_withdrawal(student,100000,keys[index],'058','1234567890').pk,results[index])
