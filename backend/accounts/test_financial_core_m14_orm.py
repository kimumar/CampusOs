"""Django ORM/transaction tests for M13-M14. Run with the project's Django test runner.
These tests are intentionally not replaced by portable rule tests.
"""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import (StudentUser, BusinessPolicyM09, RewardLedgerEntryM14,
    RewardLedgerReversalM14, RewardProgrammeActivationM14)
from .business_rules_m09 import defaults
from .financial_core_m14 import (activate_programme, activation_for,
    create_accrual, reverse_accrual, ledger_dashboard)
from cwic.models import FinanceClose, JournalLine


@override_settings(DEBUG=False, CW_M14_FINANCIAL_CORE_ENABLED=True,
    CW_OWNER_MFA_REQUIRED=True, CW_TRUST_REQUIRED=True,
    CWIC_CANDIDATE_ENABLED=True, CW_TRUST_ENABLED=False)
class FinancialCoreM14OrmTests(TestCase):
    def setUp(self):
        self.now=timezone.now()
        self.owner=StudentUser.objects.create_superuser('m14-owner@example.test','TestOnly-Password-947!')
        FinanceClose.objects.create(pk=1,closed_before=self.now-timedelta(days=365))
        self.policy=BusinessPolicyM09.objects.create(
            configuration=defaults(),effective_at=self.now-timedelta(minutes=1),
            actor=self.owner,reason='M14 ORM test baseline')

    def test_programme_activation_is_version_bound_and_prospective(self):
        row=activate_programme(self.owner,'achievement',self.policy.pk,0,True,'M14 ORM activation test')
        self.assertEqual(row.policy_id,self.policy.pk)
        self.assertIsNone(activation_for('achievement',self.now))
        self.assertEqual(activation_for('achievement',timezone.now()).pk,row.pk)
        with self.assertRaises(ValueError):
            activate_programme(self.owner,'campus',self.policy.pk,0,True,'Backdate must fail',self.now-timedelta(days=1))

    def test_accrual_is_journaled_idempotent_and_reversal_is_append_only(self):
        entry=create_accrual(category='personal_commission',beneficiary=self.owner,
            source_key='orm-test-personal-commission-1',source_type='test',source_id=1,
            amount_kobo=190000,policy=self.policy,occurred_at=self.now,
            cash_eligible=True,metadata={'test':True})
        replay=create_accrual(category='personal_commission',beneficiary=self.owner,
            source_key='orm-test-personal-commission-1',source_type='test',source_id=1,
            amount_kobo=190000,policy=self.policy,occurred_at=self.now,
            cash_eligible=True,metadata={'test':True})
        self.assertEqual(entry.pk,replay.pk)
        journal_lines=list(entry.journal_entry.lines.all())
        self.assertEqual(sum(x.debit_kobo for x in journal_lines),
                         sum(x.credit_kobo for x in journal_lines))
        reversal=reverse_accrual(entry,50000,'orm-test-refund-1','Test partial refund')
        replay_reversal=reverse_accrual(entry,50000,'orm-test-refund-1','Test partial refund')
        self.assertEqual(reversal.pk,replay_reversal.pk)
        with self.assertRaises(ValueError):
            reverse_accrual(entry,50000,'orm-test-refund-1','Conflicting reversal reason')
        self.assertEqual(entry.amount_kobo,190000)
        self.assertEqual(RewardLedgerReversalM14.objects.filter(entry=entry).count(),1)
        self.assertEqual(reversal.receivable_kobo,0)
        self.assertEqual(ledger_dashboard(self.owner)['personal_commission']['net_kobo'],140000)
        with self.assertRaises(ValueError):
            reverse_accrual(entry,150000,'orm-test-refund-2','Over reversal must fail')

    def test_partial_paid_reward_refund_splits_receivable_from_unpaid_payable(self):
        entry=create_accrual(category='personal_commission',beneficiary=self.owner,
            source_key='orm-test-partially-paid-commission',source_type='test',source_id=2,
            amount_kobo=100000,policy=self.policy,occurred_at=self.now,
            cash_eligible=True,metadata={'test':True})
        # The service's paid-allocation query is separately covered by the
        # withdrawal integration suite. Here, inject its verified 80,000-kobo
        # result to assert the accounting split for a 50,000-kobo reversal.
        with patch(reverse_accrual.__module__+'.ledger_paid_unrecovered',return_value=80000):
            reversal=reverse_accrual(entry,50000,'orm-test-partial-paid-refund','Partial paid reward refund')
        self.assertEqual(reversal.receivable_kobo,30000)
        lines={row.account:(row.debit_kobo,row.credit_kobo) for row in reversal.journal_entry.lines.all()}
        self.assertEqual(lines['ambassador_receivable'],(30000,0))
        self.assertEqual(lines['student_referral_payable'],(20000,0))

    @override_settings(CW_STUDENT_WITHDRAWALS_ENABLED=True,CW_STUDENT_CASH_REFERRALS='all')
    def test_published_withdrawal_activation_does_not_rewrite_policy_version(self):
        activation=activate_programme(self.owner,'unified_withdrawals',self.policy.pk,0,True,'M14 withdrawal activation test')
        self.assertEqual(activation.policy_id,self.policy.pk)
        self.assertEqual(RewardProgrammeActivationM14.objects.filter(programme='unified_withdrawals').count(),1)

    def test_journal_line_failure_rolls_back_header(self):
        from cwic.services import post_journal
        from cwic.models import JournalEntry
        with patch('cwic.services.JournalLine.objects.bulk_create',side_effect=RuntimeError('synthetic line failure')):
            with self.assertRaises(RuntimeError):
                post_journal(reference='m45a-rollback-fixture',occurred_at=self.now,description='Synthetic rollback',lines=[('commission_expense',50000,0),('student_referral_payable',0,50000)])
        self.assertFalse(JournalEntry.objects.filter(reference='m45a-rollback-fixture').exists())

    def test_existing_journal_cannot_be_reused_or_repriced(self):
        from cwic.services import post_journal
        j=post_journal(reference='m14-existing-journal-r19',occurred_at=self.now,description='Fixture liability',lines=[('commission_expense',50000,0),('student_referral_payable',0,50000)])
        def accrue(key,amount=50000):
            return create_accrual(category='personal_commission',beneficiary=self.owner,source_key=key,source_type='test',source_id=55,amount_kobo=amount,policy=self.policy,occurred_at=self.now,existing_journal=j)
        with self.assertRaises(ValueError):accrue('r19-invalid',30000)
        first=accrue('r19-valid')
        self.assertEqual(accrue('r19-valid').pk,first.pk)
        with self.assertRaises(ValueError):accrue('r19-duplicate')
        self.assertEqual(RewardLedgerEntryM14.objects.filter(journal_entry=j).count(),1)

from django.test import TransactionTestCase

class ConcurrentRewardReversalR19(TransactionTestCase):
    """Disposable PostgreSQL only: repeated concurrent callbacks cannot double reverse."""
    def test_eight_identical_refunds(self):
        from django.db import connection,close_old_connections
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        if connection.vendor!='postgresql':self.skipTest('PostgreSQL row locking required')
        now=timezone.now()
        user=StudentUser.objects.create_superuser('concurrency-r19@example.test','Synthetic-Only-947!')
        FinanceClose.objects.get_or_create(pk=1)
        entry=create_accrual(category='personal_commission',beneficiary=user,source_key='r19-concurrent-fixture',source_type='test',source_id=1,amount_kobo=100000,occurred_at=now)
        barrier=Barrier(8)
        def worker(i):
            close_old_connections()
            try:
                barrier.wait(timeout=20)
                return reverse_accrual(entry,40000,'r19-concurrent-refund','Synthetic concurrent refund').pk
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=8) as pool:ids=list(pool.map(worker,range(8)))
        self.assertEqual(len(set(ids)),1)
        self.assertEqual(RewardLedgerReversalM14.objects.filter(entry=entry).count(),1)
