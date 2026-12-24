import unittest
from types import SimpleNamespace
from accounts.plan_rules056 import PLANS,catalogue,new_sale_price,availability
from cwic.finance_rules056 import disposal_lines
from cwic.finance_rules053 import summarize
from cwic.finance_rules055k import cash_flow
from cwic.policy import balanced_posting
from cwic.finance_math051 import earned_amount
from datetime import datetime,timezone,timedelta

class FinanceCompletionRules056(unittest.TestCase):
    def config(self,**kwargs):
        return SimpleNamespace(**(dict(monthly_intro_price_ngn=300,monthly_price_ngn=1000,quarterly_price_ngn=3000,monthly_sales_enabled=True,quarterly_sales_enabled=True)|kwargs))
    def test_monthly_only_new_sales_preserve_quarterly_history(self):
        rows=catalogue(self.config());self.assertEqual([(p['key'],p['months'],p['primary'],p['enabled']) for p in rows],[('monthly',1,True,True),('quarterly',3,False,False)])
        self.assertEqual(new_sale_price(self.config(),'monthly'),1000)
        with self.assertRaises(ValueError):new_sale_price(self.config(),'quarterly')
        self.assertEqual(PLANS['quarterly'].months,3)
    def test_pause_new_sales_not_catalogue(self):
        cfg=self.config(quarterly_sales_enabled=False)
        self.assertFalse(availability(cfg)['quarterly']);self.assertEqual(len(catalogue(cfg)),2)
        with self.assertRaises(ValueError):new_sale_price(cfg,'quarterly')
        with self.assertRaises(ValueError):new_sale_price(cfg,'annual')
        self.assertEqual(new_sale_price(cfg,'monthly'),1000)
        with self.assertRaises(ValueError):new_sale_price(self.config(monthly_price_ngn=True),'monthly')
    def test_disposal_gain_loss_and_scrap(self):
        for proceeds,expected_gain,expected_loss in [(600,100,0),(200,0,300),(0,0,500),(500,0,0)]:
            lines=disposal_lines(1000,500,proceeds);balanced_posting(lines)
            s=summarize(lines);self.assertFalse(s['unclassified_accounts']);self.assertEqual(s['revenue_kobo'],expected_gain);self.assertEqual(s['expenses_kobo'],expected_loss)
            self.assertEqual(cash_flow([lines])['investing_in_kobo'],proceeds)
        with self.assertRaises(ValueError):disposal_lines(1000,1001,0)
        with self.assertRaises(ValueError):disposal_lines(1000,0,-1)
    def test_quarter_revenue_exact_and_not_upfront(self):
        start=datetime(2026,1,1,tzinfo=timezone.utc);end=datetime(2026,4,1,tzinfo=timezone.utc)
        self.assertEqual(earned_amount(300000,start,end,start),0)
        self.assertEqual(earned_amount(300000,start,end,start+timedelta(days=30)),100000)
        self.assertEqual(earned_amount(300000,start,end,end),300000)
