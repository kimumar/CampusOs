import unittest
from datetime import datetime,timedelta,timezone
from cwic.finance_rules056 import depreciation_target,depreciation_lines
from cwic.finance_rules053 import summarize
from accounts.provider_rules056 import checkout_url,confirmed_receipt,activation_allowed

class FinanceRules056(unittest.TestCase):
    def test_cumulative_rounding(self):
        start=datetime(2026,1,1,tzinfo=timezone.utc)
        targets=[depreciation_target(1001,100,3,start,start+timedelta(days=i)) for i in range(5)]
        self.assertEqual(targets,[0,300,600,901,901])
        self.assertEqual(depreciation_lines(901,600),[('depreciation_expense',301,0),('accumulated_depreciation',0,301)])
        self.assertEqual(depreciation_lines(901,901),[])
    def test_invalid_asset(self):
        now=datetime.now(timezone.utc)
        for cost,residual,life in [(100,100,5),(100,-1,5),(100,0,0),(True,0,5)]:
            with self.assertRaises(ValueError):depreciation_target(cost,residual,life,now,now)
        with self.assertRaises(ValueError):depreciation_target(100,0,5,now,now-timedelta(seconds=1))
        with self.assertRaises(ValueError):depreciation_lines(5,6)
    def test_ledger_classification(self):
        s=summarize([('equipment_cost',1000,0),('accumulated_depreciation',0,100),('depreciation_expense',100,0),('owner_capital',0,1000)])
        self.assertTrue(s['balanced']);self.assertEqual(s['assets_kobo'],900);self.assertEqual(s['expenses_kobo'],100);self.assertFalse(s['unclassified_accounts'])
    def test_checkout(self):
        self.assertTrue(checkout_url('https://checkout.paystack.com/abc'))
        for bad in ['https://checkout.paystack.com.evil.test/a','https://checkout.paystack.com@evil.test/a','https://checkout.paystack.com//evil.test','https://checkout.paystack.com/a\\b','https://checkout.paystack.com/a\n','http://checkout.paystack.com/a']:
            self.assertFalse(checkout_url(bad))
    def test_live_provider(self):
        ref='cw_'+'a'*32;data=dict(status='success',reference=ref,currency='NGN',amount=100000,customer={'email':'s@example.test'},domain='live',id=1)
        self.assertTrue(confirmed_receipt(data,ref,100000,'s@example.test',require_live=True))
        for change in [dict(domain='test'),dict(id=True),dict(amount=1),dict(customer={'email':'other@example.test'})]:
            self.assertFalse(confirmed_receipt(data|change,ref,100000,'s@example.test',require_live=True))
        self.assertFalse(activation_allowed(provider_only=True,provider_confirmed=False,reference=ref,quoted_amount=1000))
        self.assertFalse(activation_allowed(provider_only=True,provider_confirmed=True,reference=ref,quoted_amount=None))
        self.assertTrue(activation_allowed(provider_only=True,provider_confirmed=True,reference=ref,quoted_amount=1000))
        self.assertTrue(activation_allowed(provider_only=False,provider_confirmed=False,reference='legacy',quoted_amount=None))
