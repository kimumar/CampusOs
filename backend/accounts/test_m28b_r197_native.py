"""Synthetic isolated DB lifecycle acceptance. No provider calls or live money."""
from datetime import timedelta
from django.test import TestCase,override_settings
from django.utils import timezone
from unittest.mock import patch
from .models import StudentUser,SubscriptionPayment
from cwic.models import PaymentReversal055k
from cwic.subscription_rules055i import snapshot
from cwic.entitlement_reconcile056 import current_personal_payment_end
from .renewal_rules056 import reminder_for_user

@override_settings(CW_TRUST_ENABLED=False)
class LegacyRefundLifecycle(TestCase):
    def setUp(self):
        self.now=timezone.now()-timedelta(minutes=5)
        self.end=self.now+timedelta(days=10)
        self.user=StudentUser.objects.create_user(email='r197-student@example.test',email_verified=True,paid_until=self.end)
        self.owner=StudentUser.objects.create_superuser(email='r197-owner@example.test',password='synthetic')
    def payment(self,ref,start,end):
        return SubscriptionPayment.objects.create(user=self.user,plan='monthly',amount_ngn=700,external_reference=ref,verified=True,verified_at=self.now,service_starts_at=start,service_ends_at=end)
    def legacy_refund(self,p,amount=70000):
        # Represent imported reviewed historical evidence directly; normal writer
        # and journal/replay/rollback behavior are exercised in cwic.test_finance055k.
        return PaymentReversal055k.objects.create(payment=p,reference='r197-'+p.external_reference,kind='refund',amount_kobo=amount,revenue_kobo=0,deferred_kobo=amount,clearing='provider_clearing',evidence_sha256='a'*64,occurred_at=self.now,recorded_by=self.owner,entitlement_result='full_manual_review')
    def test_legacy_no_conflict_and_partial_refund(self):
        p=self.payment('legacy',None,None)
        self.assertEqual(current_personal_payment_end(self.user,timezone.now()),self.end)
        self.legacy_refund(p,10000)
        self.assertTrue(snapshot(self.user,timezone.now())['paid_access'])
    def test_ambiguous_full_refund_and_independent_grants(self):
        p=self.payment('legacy',None,None);r=self.legacy_refund(p)
        self.assertIsNone(current_personal_payment_end(self.user,timezone.now()))
        self.assertIsNone(reminder_for_user(self.user,timezone.now()))
        good_end=self.now+timedelta(days=2)
        self.payment('proven',self.now,good_end)
        self.assertEqual(current_personal_payment_end(self.user,timezone.now()),good_end)
        self.assertFalse(snapshot(self.user,good_end)['paid_access'])
        self.user.google_paid_until=self.end;self.user.save(update_fields=['google_paid_until'])
        self.assertEqual(snapshot(self.user,timezone.now())['paid_expires_at'],self.end)
        self.user.complimentary_lifetime=True;self.user.save(update_fields=['complimentary_lifetime'])
        self.assertTrue(snapshot(self.user,timezone.now())['lifetime'])
        p.refresh_from_db();r.refresh_from_db();self.user.refresh_from_db()
        self.assertIsNone(p.service_starts_at);self.assertEqual(r.amount_kobo,70000);self.assertEqual(self.user.paid_until,self.end)
    def test_future_paid_period_does_not_cover_ambiguous_refund(self):
        self.legacy_refund(self.payment('legacy',None,None))
        start=self.now+timedelta(days=2)
        self.payment('future',start,self.end)
        self.assertFalse(snapshot(self.user,timezone.now())['paid_access'])
        self.assertTrue(snapshot(self.user,start)['paid_access'])
    def test_wrong_account_never_covers_refund(self):
        self.legacy_refund(self.payment('legacy',None,None))
        other=StudentUser.objects.create_user(email='r197-other@example.test',email_verified=True)
        SubscriptionPayment.objects.create(user=other,plan='monthly',amount_ngn=700,external_reference='other',verified=True,verified_at=self.now,service_starts_at=self.now,service_ends_at=self.end)
        self.assertFalse(snapshot(self.user,timezone.now())['paid_access'])

from . import test_sponsorship_m05_runtime as sponsorship_tests
class SponsorProjectionLifecycle(sponsorship_tests.SponsorshipRuntimeM05):
    @patch('accounts.sponsorship_m05.enabled',return_value=True)
    def test_r197_projection_and_read_use_same_scope(self,_):
        from .sponsorship_m05 import fund,allocate,project
        from cwic.models import AcademicMembership
        from django.db import transaction
        a=fund(self.owner,self.agreement.pk,self.line.pk,self.bank)
        allocate(self.owner,a.pk,self.student.pk)
        self.student.refresh_from_db();self.assertEqual(self.student.sponsored_until,a.ends_at)
        AcademicMembership.objects.filter(user=self.student).update(verified=False)
        self.assertFalse(snapshot(self.student,timezone.now())['paid_access'])
        with transaction.atomic():
            locked=StudentUser.objects.select_for_update().get(pk=self.student.pk)
            project(locked,timezone.now())
        self.student.refresh_from_db();self.assertEqual(self.student.sponsored_until,a.ends_at)
        self.assertFalse(snapshot(self.student,timezone.now())['paid_access'])
        AcademicMembership.objects.filter(user=self.student).update(verified=True)
        self.assertTrue(snapshot(self.student,timezone.now())['paid_access'])

from cwic import test_finance055k as finance_tests
class RefundTransactionLifecycle(finance_tests.Finance055kTests):
    def test_r197_rollback_restores_projection_and_reversal_inventory(self):
        from cwic.models import JournalEntry
        original=self.user.paid_until
        count=PaymentReversal055k.objects.count()
        journal_count=JournalEntry.objects.count()
        with patch('cwic.finance055k.post_journal',side_effect=ValueError('synthetic posting failure')):
            with self.assertRaises(ValueError):self.reverse('r197-rollback',100000)
        self.user.refresh_from_db()
        self.assertEqual(self.user.paid_until,original)
        self.assertEqual(PaymentReversal055k.objects.count(),count)
        self.assertEqual(JournalEntry.objects.count(),journal_count)
        row=self.reverse('r197-rollback',100000)
        self.assertEqual(self.reverse('r197-rollback',100000).pk,row.pk)
