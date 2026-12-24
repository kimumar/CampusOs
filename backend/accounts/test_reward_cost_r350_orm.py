"""Native transaction coverage for non-activating reward-cost evidence."""
from django.test import TestCase
from django.utils import timezone
from .models import StudentUser, RewardLedgerEntryM14
from .financial_core_m14 import create_accrual, reverse_accrual
from .reward_cost_evidence_r350 import reward_cost_witness
from cwic.models import DomainEvent

class RewardCostEvidenceTests(TestCase):
    def setUp(self):
        self.student=StudentUser.objects.create_user('reward-r350@example.test','TestOnly-Password-947!')
        self.row=create_accrual(category='personal_commission',beneficiary=self.student,
            source_key='r350-reward-cost',source_type='test',source_id=1,amount_kobo=100,occurred_at=timezone.now())
    def test_exact_event_and_reversal(self):
        self.assertEqual(reward_cost_witness(self.row.journal_entry),('reward_ledger_accrual',self.row.pk))
        reversal=reverse_accrual(self.row,30,'r350-reward-refund','Synthetic fixture only')
        self.assertEqual(reward_cost_witness(reversal.journal_entry),('reward_ledger_reversal',reversal.pk))
    def test_missing_event_unresolved_and_conflicting_event_rejected(self):
        event=DomainEvent.objects.get(kind='finance.reward_accrued_m14',payload__entry=self.row.pk)
        DomainEvent.objects.filter(pk=event.pk).update(payload={**event.payload,'amount_kobo':101})
        with self.assertRaises(ValueError):reward_cost_witness(self.row.journal_entry)
        DomainEvent.objects.filter(pk=event.pk).delete()
        self.assertEqual(reward_cost_witness(self.row.journal_entry),('unresolved',None))
