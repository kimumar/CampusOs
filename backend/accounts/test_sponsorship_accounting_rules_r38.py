import unittest
from .sponsorship_accounting_rules_r38 import recognition_lines,consumed_return_lines,validate_sponsor_balances
class SponsorshipAccounting(unittest.TestCase):
    def test_exact_delivery(self):self.assertEqual(recognition_lines(100000,20000,50000,10000,40000),[('deferred_revenue',40000,0),('commercial_revenue',0,40000)])
    def test_overrecognition(self):
        for args in ((100,20,100,0,81),(100,0,40,20,21),(100,0,40,0,True),(100,0,0,0,1)):
            with self.assertRaises(ValueError):recognition_lines(*args)
    def test_consumed_return(self):self.assertEqual(consumed_return_lines(50000,20000,30000),[('commercial_revenue',30000,0),('bank',0,30000)])
    def test_overrefund(self):
        for args in ((100,90,11),(100,0,0),(100,0,True),(100,101,1)):
            with self.assertRaises(ValueError):consumed_return_lines(*args)

    def test_consumed_refund_does_not_debit_deferred_twice(self):
        self.assertEqual(validate_sponsor_balances(75000,0,30000,20000,75000),{'deferred_kobo':45000,'net_recognized_kobo':10000,'net_cash_kobo':55000})
        self.assertEqual(recognition_lines(75000,0,75000,30000,45000),[('deferred_revenue',45000,0),('commercial_revenue',0,45000)])
    def test_joint_balance_rejects_conflicts(self):
        for args in ((100,20,81,0,100),(100,0,50,51,100),(100,0,51,0,50),(100,0,True,0,100)):
            with self.assertRaises(ValueError):validate_sponsor_balances(*args)
