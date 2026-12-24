"""Portable source-contract checks for the M13/M14 financial core.
Does not claim Django ORM, provider, bank or native-device execution.
"""
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def read(path):
    return (ROOT/path).read_text(encoding='utf-8')

class FinancialCoreM14ContractTests(unittest.TestCase):
    def test_append_only_reward_ledger_models_and_migration(self):
        models=read('backend/accounts/models.py')
        migration=read('backend/accounts/migrations/0043_m13_m14_reward_ledger.py')
        receivable_migration=read('backend/accounts/migrations/0044_m14_reversal_receivable.py')
        for name in ('RewardEvidenceCaptureAttemptM13','RewardProgrammeActivationM14','RewardLedgerEntryM14','RewardLedgerReversalM14',
                     'RewardWithdrawalAllocationM14','RewardReviewCaseM14','RewardEvidenceProcessingM14',
                     'AchievementSubscriberCreditM14','CampusRevenueBatchM14','AnnualProfitShareCloseM14',
                     'AnnualProfitShareAllocationM14','RewardRecoveryM14'):
            self.assertIn('class '+name,models)
            self.assertIn("name='"+name+"'",migration)
        self.assertIn('source_key=models.CharField(max_length=180,unique=True)',models)
        self.assertIn('source_key',migration)
        self.assertIn('university=models.ForeignKey',models)
        self.assertIn('campus_attribution_verified',models)
        self.assertIn('last_reconciled_at',models)
        self.assertIn('refund_checked_at',models)
        self.assertIn('legacy_kobo',migration)
        self.assertIn('attempts',migration)
        self.assertIn('receivable_kobo=models.PositiveBigIntegerField(default=0)',models)
        self.assertIn("name='receivable_kobo'",receivable_migration)
        self.assertIn("('policy', models.ForeignKey(on_delete=d.PROTECT, related_name='+', to='accounts.businesspolicym09'))",migration)
        self.assertIn("('activation', models.ForeignKey(on_delete=d.PROTECT, related_name='+', to='accounts.rewardprogrammeactivationm14'))",migration)

    def test_all_five_reward_categories_have_one_ledger(self):
        models=read('backend/accounts/models.py')
        service=read('backend/accounts/financial_core_m14.py')
        for category in ('personal_commission','achievement_bonus','campus_revenue','commercial_commission','annual_profit_share'):
            self.assertIn("('"+category+"'",models)
            self.assertIn(category,service)
        self.assertIn('RewardLedgerReversalM14',service)
        self.assertIn('post_journal',service)
        self.assertIn('ambassador_receivable',service)

    def test_exact_settlement_evidence_is_required_before_reward_processing(self):
        service=read('backend/accounts/financial_core_m14.py')
        capture=read('backend/accounts/settled_evidence_m13.py')
        self.assertIn('def _verify_evidence',service)
        self.assertIn('inspect_paystack',service)
        self.assertIn('inspect_google',service)
        self.assertIn('complete_current_history',service)
        capture=read('backend/accounts/settled_evidence_m13.py')
        self.assertIn('def capture_system',capture)
        self.assertIn('def retry_pending_captures',capture)
        self.assertIn('def seed_missing_capture_attempts',capture)
        self.assertIn("capture_system('paystack'",read('backend/cwic/finance054.py'))
        self.assertIn("capture_system('google'",read('backend/accounts/google_settlement_m01.py'))
        self.assertIn('membership.updated_at <= bank',capture)
        self.assertIn("report_id = evidence.source_id",service)
        self.assertIn("get(pk=part['id'])",capture)
        self.assertIn("report_id=p.pk",capture)
        self.assertIn('allow_payment_refunds=True',service)
        self.assertIn('allow_order_refunds=True',service)
        self.assertIn('window_policy_obj',service)
        processing=service.split('def process_evidence',1)[1].split('def process_pending_evidence',1)[0]
        self.assertNotIn('beneficiary_id=evidence.user_id',processing)
        self.assertIn('Refund reconciliation is a separate bounded worker',processing)

    def test_withdrawal_path_allocates_and_settles_liabilities(self):
        withdrawals=read('backend/accounts/withdrawals_m01.py')
        service=read('backend/accounts/financial_core_m14.py')
        self.assertIn('allocate_withdrawal_sources(row)',withdrawals)
        self.assertIn('verify_withdrawal_allocations(row)',withdrawals)
        self.assertIn('payout_lines=verify_withdrawal_allocations(row)',withdrawals)
        self.assertIn('allocate_recovery_fifo',service)
        self.assertIn('RewardRecoveryM14.objects.create',service)
        self.assertIn('record_reward_cash_return',service)
        self.assertIn('allocate_recovery_fifo',service)
        self.assertIn('release_held_rewards',service)
        self.assertIn('RewardRecoveryM14.objects.create',service)
        self.assertIn("'account':'ambassador_receivable'",service)
        self.assertIn('legacy_first=False',service)

    def test_partial_paid_reversal_and_receivable_recovery_are_exact(self):
        rules=read('backend/accounts/financial_core_rules_m14.py')
        service=read('backend/accounts/financial_core_m14.py')
        commercial=read('backend/accounts/commercial_collection_m15.py')
        self.assertIn('def reversal_receivable(',rules)
        self.assertIn('reversal_receivable(amount_kobo, current_net, paid)',service)
        self.assertIn('receivable_kobo=recovery',service)
        self.assertIn("item.get('account')=='ambassador_receivable'",service)
        self.assertIn('reversal_receivable_amount(ledger,preview_reverse)',commercial)
        self.assertIn('receivable_required=case.entry.reversals.aggregate',service)
        self.assertIn("'receivable_kobo':recovery",service)

    def test_held_reward_release_revalidates_refund_and_source_evidence(self):
        service=read('backend/accounts/financial_core_m14.py')
        self.assertIn('reconcile_refunded_entries(limit=500,beneficiary_id=beneficiary_id,force=True)',service)
        self.assertIn('CampusRevenueBatchM14.objects.select_for_update().get(evidence=evidence)',service)
        self.assertIn('settlement.agreement.policy_id!=entry.policy_id',service)
        self.assertIn('AnnualProfitShareAllocationM14.objects.filter(close=close,ledger_entry=entry',service)

    def test_annual_profit_requires_closed_period_and_explicit_owner_allocation(self):
        service=read('backend/accounts/financial_core_m14.py')
        self.assertIn('close.closed_before < end',service)
        self.assertIn('source_evidence(evidence_sha256)',service)
        self.assertIn('Beneficiary allocations must equal the configured profit pool exactly',service)
        self.assertIn("appointment.cohort != 'lagos-founding'",service)
        self.assertIn('profit_allocation_components(row.pool_kobo,close_policy,allocations)',service)
        self.assertIn("'individual_kobo':individual,'team_kobo':team",service)

    def test_workers_are_gated_and_do_not_move_money(self):
        settings=read('backend/config/settings.py')
        autopilot=read('backend/cwic/autopilot052.py')
        service=read('backend/accounts/financial_core_m14.py')
        self.assertIn("CW_M14_FINANCIAL_CORE_ENABLED = os.environ.get(\"CW_M14_FINANCIAL_CORE_ENABLED\",\"0\") == \"1\"",settings)
        self.assertIn("getattr(settings,'CW_M14_FINANCIAL_CORE_ENABLED',False) and not settings.DEBUG",autopilot)
        self.assertIn("'money_moved':False",service)
        self.assertNotIn('requests.post(',service)
        task_control=read('backend/cwic/task_control_m07.py')
        self.assertIn("action in ('pause','resume')",task_control)
        self.assertIn('CW_M14_FINANCIAL_CORE_ENABLED',settings)
        self.assertIn('reward_capture_evidence_m13',autopilot)

    def test_owner_controls_cover_activation_evidence_profit_and_review(self):
        view=read('backend/accounts/business_views_m09.py')
        template=read('backend/accounts/templates/accounts/business_m09.html')
        for action in ('activate_reward_programme','process_reward_evidence','reconcile_reward_refunds',
                       'prepare_profit_close','approve_profit_close','resolve_reward_case'):
            self.assertIn("action=='"+action+"'",view)
            self.assertIn(action,template)

if __name__=='__main__':
    unittest.main()
