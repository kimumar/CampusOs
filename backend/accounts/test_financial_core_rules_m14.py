import unittest
from datetime import datetime, timezone
from .business_rules_m09 import defaults
from .financial_core_rules_m14 import (add_months, campus_split, achievement_increment,
    cumulative_reversal, profit_pool, allocate_fifo, payout_journal_lines,
    allocate_recovery_fifo, reversal_receivable)


class FinancialCoreRulesM14Tests(unittest.TestCase):
    def test_approved_campus_split_all_five_roles(self):
        result = campus_split(1_000_000, defaults(), ('lead','growth','media','partnerships','community'))
        self.assertEqual(result['pool_kobo'], 75_000)
        self.assertEqual(result['allocations_kobo'], {'lead':22_500,'growth':13_125,'media':13_125,'partnerships':13_125,'community':13_125})
        self.assertEqual(result['unallocated_kobo'], 0)

    def test_vacant_roles_leave_unallocated_value_with_company(self):
        result = campus_split(1_000_000, defaults(), ('lead','growth'))
        self.assertEqual(result['allocations_kobo'], {'lead':22_500,'growth':13_125})
        self.assertEqual(result['unallocated_kobo'], 39_375)

    def test_achievement_thresholds_are_incremental_not_repeated(self):
        p = defaults()
        self.assertEqual(achievement_increment(p,24,0)['increment_kobo'],0)
        self.assertEqual(achievement_increment(p,25,0)['increment_kobo'],250_000)
        self.assertEqual(achievement_increment(p,50,250_000)['increment_kobo'],250_000)
        self.assertEqual(achievement_increment(p,100,500_000)['increment_kobo'],500_000)

    def test_partial_refund_rounding_is_cumulative_and_idempotent(self):
        first = cumulative_reversal(100_000, 7_500, 0, 33_333, 0)
        self.assertEqual(first, 2_499)
        second = cumulative_reversal(100_000, 7_500, 33_333, 66_667, first)
        self.assertEqual(second, 5_001)
        self.assertEqual(first + second, 7_500)

    def test_annual_profit_pool_uses_profit_after_reserve(self):
        self.assertEqual(profit_pool(10_000_000,2_000_000,750)['pool_kobo'],600_000)
        self.assertEqual(profit_pool(-100,0,750)['pool_kobo'],0)

    def test_fifo_allocation_and_legacy_remainder(self):
        rows=[{'id':1,'available_kobo':300,'account':'student_referral_payable'},
              {'id':2,'available_kobo':200,'account':'ambassador_payable'}]
        result=allocate_fifo(600,rows)
        self.assertEqual(result['allocated_kobo'],500)
        self.assertEqual(result['legacy_remainder_kobo'],100)

    def test_payout_journal_reconciles_liability_and_legacy(self):
        lines=payout_journal_lines(600,[{'amount_kobo':300,'account':'student_referral_payable'},
                                        {'amount_kobo':200,'account':'ambassador_payable'}])
        self.assertEqual(sum(d for _,d,_ in lines),600)
        self.assertEqual(sum(c for _,_,c in lines),600)
        self.assertIn(('commission_expense',100,0),lines)


    def test_partial_cash_recovery_is_source_attributed(self):
        result=allocate_recovery_fifo(450,100,[
            {'id':2,'available_kobo':200,'account':'ambassador_payable'},
            {'id':1,'available_kobo':300,'account':'student_referral_payable'}])
        self.assertEqual(result['legacy_kobo'],100)
        self.assertEqual(result['allocations'],[{'id':2,'amount_kobo':200,'account':'ambassador_payable'},
                                               {'id':1,'amount_kobo':150,'account':'student_referral_payable'}])
        with self.assertRaises(ValueError):
            allocate_recovery_fifo(601,100,[{'id':2,'available_kobo':200,'account':'ambassador_payable'}])

    def test_reversal_only_creates_receivable_for_paid_amount_above_new_entitlement(self):
        # ₦1,000 reward, ₦800 already paid, ₦500 reversal: only ₦300 is
        # recoverable; the remaining ₦200 reverses the unpaid payable.
        self.assertEqual(reversal_receivable(50_000,100_000,80_000),30_000)
        self.assertEqual(reversal_receivable(10_000,100_000,80_000),0)
        # If prior refunds already made the beneficiary overpaid, each new
        # reversal adds only its incremental receivable.
        self.assertEqual(reversal_receivable(30_000,50_000,80_000),30_000)
        # Cash already returned reduces the paid cash exposure.
        self.assertEqual(reversal_receivable(30_000,50_000,40_000),20_000)
        with self.assertRaises(ValueError):
            reversal_receivable(101,100,100)

    def test_recovery_can_clear_receivable_and_restore_payable_for_same_entry(self):
        result=allocate_recovery_fifo(700,100,[
            {'id':7,'available_kobo':300,'account':'ambassador_receivable'},
            {'id':7,'available_kobo':300,'account':'ambassador_payable'},
        ],legacy_first=False)
        self.assertEqual(result['legacy_kobo'],100)
        self.assertEqual(result['allocations'],[
            {'id':7,'amount_kobo':300,'account':'ambassador_receivable'},
            {'id':7,'amount_kobo':300,'account':'ambassador_payable'},
        ])
        with self.assertRaises(ValueError):
            allocate_recovery_fifo(701,100,[
                {'id':7,'available_kobo':300,'account':'ambassador_receivable'},
                {'id':7,'available_kobo':300,'account':'ambassador_payable'},
            ],legacy_first=False)

    def test_add_months_clamps_end_of_month(self):
        value=datetime(2026,1,31,tzinfo=timezone.utc)
        self.assertEqual(add_months(value,1).day,28)
        with self.assertRaises(ValueError): add_months(datetime(2026,1,1),1)

    def test_unknown_allocation_account_rejected(self):
        with self.assertRaises(ValueError): allocate_fifo(1,[{'id':1,'available_kobo':1,'account':'bank'}])


if __name__ == '__main__':
    unittest.main()


class QualifyingPaidPeriodsR20Tests(unittest.TestCase):
    def test_later_period_can_qualify_and_fully_refunded_period_is_excluded(self):
        from .financial_core_rules_m14 import qualifying_paid_periods
        from datetime import timedelta
        start=datetime(2026,1,1,tzinfo=timezone.utc)
        periods=[dict(provider='paystack',source_id=i+1,gross_kobo=30000,net_kobo=28000,service_start=start+timedelta(days=31*i),service_end=start+timedelta(days=31*(i+1)),bank_at=start+timedelta(days=31*i+2)) for i in range(3)]
        self.assertEqual([p['source_id'] for p in qualifying_paid_periods(periods,{('paystack',1):0,('paystack',2):30000,('paystack',3):100})],[1,3])
        with self.assertRaises(ValueError):qualifying_paid_periods(periods,{('paystack',1):0})
        with self.assertRaises(ValueError):qualifying_paid_periods(periods,{('paystack',1):0,('paystack',2):30001,('paystack',3):0})


class FrozenAchievementWindowR21Tests(unittest.TestCase):
    def setUp(self):
        from datetime import timedelta
        self.start=datetime(2026,1,1,tzinfo=timezone.utc)
        self.end=self.start+timedelta(days=90)
        self.periods=[dict(provider='paystack',source_id=i+1,gross_kobo=30000,net_kobo=28000,service_start=self.start+timedelta(days=30*i),service_end=self.start+timedelta(days=30*(i+1)),bank_at=self.start+timedelta(days=30*i+2)) for i in range(4)]
        self.refunds={('paystack',i+1):0 for i in range(4)}
    def qualify(self,required=3,bound=None):
        from .financial_core_rules_m14 import achievement_window_periods
        return achievement_window_periods(self.periods,self.refunds,start=self.start,end=self.end,required=required,bound_at=bound or self.start)
    def test_later_full_refund_revokes_qualification(self):
        self.assertEqual(len(self.qualify()),3)
        self.refunds[('paystack',2)]=30000
        self.assertEqual(self.qualify(),[])
        self.assertEqual([x['source_id'] for x in self.qualify(2)],[1,3])
    def test_partial_refund_keeps_paid_period(self):
        self.refunds[('paystack',2)]=29999
        self.assertEqual(len(self.qualify()),3)
    def test_outside_window_or_before_binding_never_qualifies(self):
        from datetime import timedelta
        self.assertEqual(self.qualify(4),[])
        self.assertEqual(self.qualify(3,self.start+timedelta(days=1)),[])
    def test_missing_refund_evidence_fails_closed(self):
        del self.refunds[('paystack',2)]
        with self.assertRaises(ValueError):self.qualify()
