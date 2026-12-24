"""Native lock-capable DB acceptance only; synthetic records, no provider calls.
Run separately from serial SQLite acceptance. A skip is not concurrency evidence.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import timedelta
from django.db import close_old_connections, connections
from django.test import TransactionTestCase, override_settings, skipUnlessDBFeature
from .models import CampusBusinessSettings, SubscriptionPayment
from .subscription_service import verify_recorded_payment
from cwic import test_finance055k as fixture
from cwic.finance052 import post_verified_payment
from cwic.finance055k import record_reversal
from cwic.models import PaymentReversal055k, JournalEntry

@override_settings(CW_TRUST_ENABLED=False,CWIC_CANDIDATE_ENABLED=True,CW_OWNER_MFA_REQUIRED=False,CW_SUBSCRIPTION_PROVIDER_ONLY=False)
@skipUnlessDBFeature('has_select_for_update')
class LifecycleLockAcceptance(TransactionTestCase):
    def setUp(self):
        fixture.Finance055kTests.setUp(self)
        CampusBusinessSettings.current()
    def reverse(self,p,ref,amount):
        return record_reversal(actor=self.owner,payment_reference=p.external_reference,reference=ref,kind='refund',amount=amount,occurred_at=self.now+timedelta(minutes=2),evidence=self.digest).pk
    def race(self,a,b):
        gate=Barrier(2,timeout=15)
        def task(fn):
            close_old_connections()
            try:
                gate.wait();return fn()
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(task,a);second=pool.submit(task,b)
            return first.result(timeout=60),second.result(timeout=60)
    def test_same_reversal_reference_only_posts_once(self):
        a,b=self.race(lambda:self.reverse(self.p,'r197-concurrent',20000),lambda:self.reverse(self.p,'r197-concurrent',20000))
        self.assertEqual(a,b)
        self.assertEqual(PaymentReversal055k.objects.filter(payment=self.p).count(),1)
        self.assertEqual(JournalEntry.objects.filter(reference=f'reversal:{a}').count(),1)
    def test_two_full_refunds_preserve_exact_tail(self):
        final=self.end+timedelta(days=30)
        self.user.paid_until=final;self.user.save(update_fields=['paid_until'])
        later=SubscriptionPayment.objects.create(user=self.user,plan='monthly',external_reference='r197-concurrent-later',amount_ngn=1000,verified=True,verified_at=self.now,service_starts_at=self.end,service_ends_at=final)
        post_verified_payment(later)
        self.race(lambda:self.reverse(self.p,'r197-refund-first',100000),lambda:self.reverse(later,'r197-refund-later',100000))
        self.user.refresh_from_db();self.assertEqual(self.user.paid_until,self.now)
        self.assertTrue(self.user.complimentary_lifetime)
        self.assertEqual(PaymentReversal055k.objects.filter(payment__user=self.user).count(),2)
    def test_refund_and_renewal_preserve_new_period(self):
        cfg=CampusBusinessSettings.current()
        renewal=SubscriptionPayment.objects.create(user=self.user,plan='monthly',external_reference='r197-concurrent-renewal',amount_ngn=cfg.monthly_price_ngn)
        self.race(lambda:self.reverse(self.p,'r197-concurrent-refund',100000),lambda:verify_recorded_payment(renewal.pk).pk)
        renewal.refresh_from_db();self.user.refresh_from_db()
        self.assertTrue(renewal.verified);self.assertLess(renewal.service_starts_at,renewal.service_ends_at)
        self.assertEqual(self.user.paid_until,renewal.service_ends_at)
        self.assertTrue(self.user.complimentary_lifetime)
        self.assertEqual(PaymentReversal055k.objects.filter(payment=self.p).count(),1)
        self.assertEqual(JournalEntry.objects.filter(reference=f'receipt:{renewal.pk}').count(),1)
