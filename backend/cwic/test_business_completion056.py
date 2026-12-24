"""Synthetic database tests; no provider, email or source network access."""
from datetime import timedelta
from django.test import TestCase,override_settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from accounts.models import StudentProfile,SubscriptionEmailPreference
from accounts.management.commands.send_subscription_reminders import claim
from .models import GovernanceRequest,DomainEvent,JournalEntry,JournalLine,WorkLifeTool,WorkLifeLinkDay056
from .governance054 import correct_preferred_name
from .finance_health056 import diagnostics
from .worklife_health056 import record_observation

@override_settings(CW_TRUST_ENABLED=False,CWIC_CANDIDATE_ENABLED=True)
class BusinessCompletion056(TestCase):
    def setUp(self):
        U=get_user_model();self.now=timezone.now()
        self.owner=U.objects.create_superuser(email='owner-h@example.test',password='synthetic')
        self.student=U.objects.create_user(email='student-h@example.test',email_verified=True,paid_until=self.now+timedelta(days=1))
    def test_claim_once_and_opt_out(self):
        p=SubscriptionEmailPreference.objects.create(user=self.student,opted_in=True)
        self.assertIsNotNone(claim(p.pk,self.now))
        self.assertIsNone(claim(p.pk,self.now))
        p.refresh_from_db();self.assertIsNone(p.last_sent_at)
        p.opted_in=False;p.save(update_fields=['opted_in'])
        self.assertIsNone(claim(p.pk,self.now+timedelta(days=2)))
    def test_reviewed_correction_is_narrow_and_replay_safe(self):
        p=StudentProfile.objects.create(user=self.student,preferred_name='Old')
        r=GovernanceRequest.objects.create(user=self.student,kind='data_correction',detail='Please correct preferred name to New')
        with self.assertRaises(PermissionError):correct_preferred_name(self.student,r.pk,'Old','New','Reviewed')
        with self.assertRaises(ValueError):correct_preferred_name(self.owner,r.pk,'Stale','New','Reviewed')
        correct_preferred_name(self.owner,r.pk,'Old','New','Reviewed student request')
        p.refresh_from_db();r.refresh_from_db();self.assertEqual(p.preferred_name,'New');self.assertEqual(r.status,'reviewed')
        self.assertEqual(DomainEvent.objects.filter(key=f'governance:correction:{r.pk}').count(),1)
        with self.assertRaises(ValueError):correct_preferred_name(self.owner,r.pk,'New','Other','Reviewed')
    def test_ledger_detects_empty_unbalanced_and_clearing(self):
        JournalEntry.objects.create(reference='h-empty',description='Synthetic',occurred_at=self.now)
        bad=JournalEntry.objects.create(reference='h-bad',description='Synthetic',occurred_at=self.now)
        JournalLine.objects.create(entry=bad,account='provider_clearing',debit_kobo=123)
        JournalLine.objects.create(entry=bad,account='deferred_revenue',credit_kobo=100)
        d=diagnostics();self.assertEqual(d['invalid_journal_entries'],2);self.assertEqual(d['recorded_provider_clearing_net_kobo'],123)
    def test_unallocated_bank_diagnostics_are_gross_and_read_only(self):
        from hashlib import sha256
        from .models import BankStatementLine
        for ref,amount in [('credit',1234),('debit',-500)]:
            BankStatementLine.objects.create(fingerprint=sha256(ref.encode()).hexdigest(),bank_reference=ref,
                occurred_at=self.now,signed_kobo=amount,imported_by=self.owner)
        d=diagnostics()
        self.assertEqual(d['unallocated_bank_receipts_count'],1)
        self.assertEqual(d['unallocated_bank_debits_count'],1)
        self.assertEqual(d['unallocated_bank_receipts_kobo'],1234)
        self.assertEqual(d['unallocated_bank_debits_kobo'],500)
        self.assertEqual(d['bank_lines_with_conflicting_match_routes'],0)
        self.assertEqual(BankStatementLine.objects.count(),2)
    def test_worklife_history_url_and_time_fences(self):
        self.now=self.now.replace(hour=12,minute=0,second=0,microsecond=0)
        tool=WorkLifeTool.objects.create(tool_id='test-h',name='Test',category='Academic',url='https://worklife-tools.online/old/')
        self.assertTrue(record_observation(tool.pk,tool.url,'missing',self.now))
        self.assertTrue(record_observation(tool.pk,tool.url,'reachable',self.now+timedelta(seconds=1)))
        self.assertFalse(record_observation(tool.pk,tool.url,'missing',self.now))
        old=tool.url;tool.url='https://worklife-tools.online/new/';tool.save(update_fields=['url'])
        self.assertFalse(record_observation(tool.pk,old,'missing',self.now+timedelta(seconds=2)))
        self.assertEqual(WorkLifeLinkDay056.objects.filter(tool=tool).count(),1)
        self.assertEqual(WorkLifeLinkDay056.objects.get(tool=tool).status,'reachable')
