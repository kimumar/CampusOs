import unittest
from .withdrawal_rules_m01 import balances, require_amount

class WithdrawalRules(unittest.TestCase):
    def test_minimum(self):
        for x in [0,99999,-1,True,'100000',1000.0]:
            with self.assertRaises(ValueError):require_amount(x,200000)
    def test_exact_threshold(self):self.assertEqual(require_amount(100000,100000),100000)
    def test_overdraw(self):
        with self.assertRaises(ValueError):require_amount(100001,100000)
    def test_pending_not_available(self):self.assertEqual(balances(65000,200000,0,0)['available_kobo'],65000)
    def test_reserved_and_paid(self):self.assertEqual(balances(300000,0,100000,100000)['available_kobo'],100000)
    def test_recovery_hold(self):self.assertEqual(balances(0,0,0,100000)['recovery_hold_kobo'],100000)
    def test_negative_and_bool(self):
        for x in [-1,True,None]:
            with self.assertRaises(ValueError):balances(x,0,0,0)
