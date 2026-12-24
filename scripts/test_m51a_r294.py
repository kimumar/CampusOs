import unittest
from accounts.sponsorship_rules_m05 import provider_funding_lines
from accounts.renewal_rules056 import purchase_provider_ready
from accounts.opay_checkout_rules_m51a import non_subscription_order_binding

class SponsorFunding(unittest.TestCase):
    def test_exact_fee(self):
        self.assertEqual(provider_funding_lines(75000,75000,1000,74000),[('bank',74000,0),('deferred_revenue',0,75000),('processing_expense',1000,0)])
    def test_zero_fee(self):self.assertEqual(provider_funding_lines(75000,75000,0,75000),[('bank',75000,0),('deferred_revenue',0,75000)])
    def test_partial_and_wrong_fee(self):
        for a in [(75000,74000,0,74000),(75000,75000,1000,73000),(75000,75000,-1,75001),(75000,75000,75000,0),(True,True,0,True)]:
            with self.subTest(a=a),self.assertRaises(ValueError):provider_funding_lines(*a)

class RenewalReadiness(unittest.TestCase):
    def test_independent_provider(self):
        self.assertTrue(purchase_provider_ready(False,True));self.assertTrue(purchase_provider_ready(True,False))
    def test_no_live_provider(self):self.assertFalse(purchase_provider_ready(False,False));self.assertFalse(purchase_provider_ready(1,'sandbox'))

class NonSubscriptionBinding(unittest.TestCase):
    def setUp(self):self.b={'reference':'opay_'+'a'*32,'provider':'opay','environment':'live','amount_kobo':75000,'account':'student','campaign':'campaign','route':'direct','invoice':1}
    def check(self,b):return non_subscription_order_binding(b,reference='opay_'+'a'*32,account='student',amount_kobo=75000)
    def test_commercial(self):self.assertTrue(self.check(self.b))
    def test_sponsor(self):self.assertTrue(self.check({'reference':'opay_'+'a'*32,'provider':'opay','environment':'live','amount_kobo':75000,'account':'sponsor-2','operator':'student','agreement':1,'sponsor':2,'invoice':3}))
    def test_foreign_or_orphan(self):
        for b in [{},{**self.b,'account':'other'},{**self.b,'amount_kobo':1},{**self.b,'environment':'sandbox'},{**self.b,'payment':1},{**self.b,'invoice':False}]:self.assertFalse(self.check(b))
