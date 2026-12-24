import unittest
from datetime import date,datetime,timezone,timedelta
from .r12_rules import release_config,update_state,week_bounds,score,invoice_state,recovery_lines
from cwic.finance_rules053 import summarize
from cwic.finance_rules055k import cash_flow

class ReleaseRules(unittest.TestCase):
    def setUp(self):
        self.config=dict(minimum_build=12,recommended_build=14,update_url='https://play.google.com/store/apps/details?id=com.example.campusos_mobile',disabled_notifications=['academic'],retention_push_enabled=True,community_writes_enabled=False)
    def test_required_recommended_current(self):
        p=release_config(self.config,{'academic'})
        for build,state in [('', 'required'),('11','required'),('12','recommended'),('14','current'),('999999999999','required')]:self.assertEqual(update_state(p,build),state)
    def test_bad_builds(self):
        for bad in [-1,True,15,2**32]:
            with self.assertRaises(ValueError):release_config(dict(self.config,minimum_build=bad),{'academic'})
    def test_wrong_listing(self):
        for bad in ['https://evil.example/store/apps/details?id=com.example.campusos_mobile','https://play.google.com/store/apps/details?id=another.app','http://play.google.com/store/apps/details?id=com.example.campusos_mobile']:
            with self.assertRaises(ValueError):release_config(dict(self.config,update_url=bad),{'academic'})
    def test_categories_and_booleans(self):
        for change in [{'disabled_notifications':['bad']},{'disabled_notifications':['academic','academic']},{'community_writes_enabled':1}]:
            with self.assertRaises(ValueError):release_config(dict(self.config,**change),{'academic'})
    def test_zero_minimum(self):
        self.assertEqual(update_state(dict(self.config,minimum_build=0,recommended_build=0),''),'current')

class PerformanceRules(unittest.TestCase):
    def test_week(self):
        self.assertEqual(week_bounds(date(2026,12,7)),(date(2026,12,7),date(2026,12,14)))
        with self.assertRaises(ValueError):week_bounds(date(2026,12,8))
    def test_score(self):
        self.assertEqual(score({'verified_new_paid':2,'reviewed_leads':3,'funded_contracts':1}),19)
        with self.assertRaises(ValueError):score({'verified_new_paid':-1,'reviewed_leads':3,'funded_contracts':1})

class InvoiceRules(unittest.TestCase):
    def test_lifecycle(self):
        now=datetime.now(timezone.utc);due=now+timedelta(days=1)
        for voided,funded,returned,when,state in [(False,0,0,now,'issued'),(False,0,0,due,'overdue'),(True,0,0,now,'void'),(False,100,0,now,'paid'),(False,100,30,now,'partially_refunded'),(False,100,100,now,'refunded')]:
            self.assertEqual(invoice_state(voided=voided,funded=funded,returned=returned,total=100,due=due,now=when),state)
    def test_invalid(self):
        now=datetime.now(timezone.utc)
        for v,f,r in [(True,100,0),(False,100,101),(False,0,1)]:
            with self.assertRaises(ValueError):invoice_state(voided=v,funded=f,returned=r,total=100,due=now,now=now)

class RecoveryRules(unittest.TestCase):
    def test_lines(self):
        self.assertEqual(recovery_lines('tax',20,80,100),[('bank',20,0),('tax_expense',0,20)])
        self.assertEqual(recovery_lines('direct_cost',10,0,10),[('bank',10,0),('commercial_direct_cost_expense',0,10)])
    def test_cap(self):
        for args in [('tax',21,80,100),('tax',0,0,100),('tax',True,0,100),('other',10,0,100)]:
            with self.assertRaises(ValueError):recovery_lines(*args)
    def test_cashflow_accounts(self):
        result=cash_flow([[('bank',0,200),('commercial_direct_cost_expense',200,0)],recovery_lines('direct_cost',50,0,200)])
        self.assertEqual(result['operating_out_kobo'],200);self.assertEqual(result['operating_in_kobo'],50);self.assertTrue(result['classification_complete'])
    def test_finance_summary_accounts(self):
        result=summarize([('bank',0,200),('commercial_direct_cost_expense',150,0),('subscription_discount_expense',50,0)])
        self.assertEqual(result.get('unclassified_accounts'),[])
