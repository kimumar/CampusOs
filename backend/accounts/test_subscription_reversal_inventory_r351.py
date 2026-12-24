"""Local fixtures for closed period reversal witness integrity; no live providers."""
from datetime import datetime, timezone
from hashlib import sha256
from django.test import TestCase
from cwic.models import FinanceAttachment, JournalEntry, PaymentReversal055k, ReversalPosting055m
from cwic.services import post_journal
from cwic.finance_rules055k import reversal_lines
from .models import StudentUser, SubscriptionPayment
from .subscription_reversal_inventory_r351 import period_inventory


class WebReversalInventoryTests(TestCase):
    def setUp(self):
        self.actor = StudentUser.objects.create_superuser('r351-test-owner@example.test', 'Synthetic-R351-Owner!2026')
        self.student = StudentUser.objects.create_user('r351-test-student@example.test','Synthetic-R351-Student!2026')
        self.start = datetime(2025,2,1,tzinfo=timezone.utc)
        self.end = datetime(2025,3,1,tzinfo=timezone.utc)
        original = datetime(2025,1,1,tzinfo=timezone.utc)
        self.payment = SubscriptionPayment.objects.create(user=self.student, plan='monthly',
            external_reference='r351-synthetic-paystack', amount_ngn=300,
            verified=True, verified_at=original, service_starts_at=original,
            service_ends_at=self.start)
        post_journal(reference=f'receipt:{self.payment.pk}', occurred_at=original,
            description='Synthetic receipt',lines=[('deferred_revenue',0,30000),('provider_clearing',30000,0)])
        content=b'Isolated synthetic reversal evidence only'
        self.digest=sha256(content).hexdigest()
        FinanceAttachment.objects.create(sha256=self.digest,content=content,size=len(content),
            content_type='text/plain',uploaded_by=self.actor)

    def reversal(self, *, amount=1000, journal=True):
        occurred=datetime(2025,1,15,tzinfo=timezone.utc)
        posted=datetime(2025,2,2,tzinfo=timezone.utc)
        row=PaymentReversal055k.objects.create(reference=f'r351-test-refund-{PaymentReversal055k.objects.count()}',
            payment=self.payment,kind='refund',amount_kobo=amount,revenue_kobo=0,
            deferred_kobo=amount,commission_kobo=0,clearing='provider_clearing',
            evidence_sha256=self.digest,occurred_at=occurred,recorded_by=self.actor)
        ReversalPosting055m.objects.create(reversal=row,posting_at=posted,
            reason='Synthetic late posting evidence',reviewed_by=self.actor)
        if journal:
            post_journal(reference=f'reversal:{row.pk}',occurred_at=posted,
                description='Owner-reviewed final payment reversal',
                lines=reversal_lines(amount,0,amount,0,False,'provider_clearing'))
        return row

    def test_posting_period_and_unassigned_without_original_snapshot(self):
        row=self.reversal()
        result=period_inventory(self.start,self.end)
        self.assertEqual(result['reversal_count'],1)
        self.assertEqual(result['rows'][0]['gross_reversal_kobo'],1000)
        self.assertEqual(result['rows'][0]['deferred_reversal_kobo'],1000)
        self.assertIsNone(result['rows'][0]['university_id'])
        self.assertEqual(result['rows'][0]['unlinked_count'],1)
        self.assertFalse(result['payout_authorized'])
        self.assertEqual(result['sources'][0]['reversal_id'],row.pk)
        self.assertEqual(period_inventory(datetime(2025,1,1,tzinfo=timezone.utc),self.start)['reversal_count'],0)
    def test_missing_orphaned_or_over_cap_sources_rejected(self):
        row=self.reversal(journal=False)
        with self.assertRaisesRegex(ValueError,'Missing or orphaned'):
            period_inventory(self.start,self.end)
    def test_historical_cumulative_cap(self):
        self.reversal(amount=20000);self.reversal(amount=15000)
        with self.assertRaisesRegex(ValueError,'Refund exceeds'):
            period_inventory(self.start,self.end)
    def test_orphan_journal(self):
        post_journal(reference='reversal:999999',occurred_at=self.start,
            description='Owner-reviewed final payment reversal',
            lines=reversal_lines(1000,0,1000,0,False,'provider_clearing'))
        with self.assertRaisesRegex(ValueError,'Missing or orphaned'):
            period_inventory(self.start,self.end)
