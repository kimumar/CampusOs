import unittest
from .payout_recovery_rules_m01 import exposure,verify_binding
from .withdrawal_rules_m01 import balances
class RecoveryRules(unittest.TestCase):
    def test_refunded_paid_commission(self):
        self.assertEqual(exposure(70000,100000,0)['paid_recovery_kobo'],30000)
    def test_pending_reservation_not_paid_debt(self):
        self.assertEqual(exposure(90000,0,100000)['reservation_shortfall_kobo'],10000)
        self.assertEqual(exposure(90000,0,100000)['paid_recovery_kobo'],0)
    def test_debt_and_reservation(self):
        self.assertEqual(exposure(50000,100000,100000)['recovery_hold_kobo'],150000)
    def test_future_earnings_offset(self):
        self.assertEqual(balances(140000,999999,0,100000)['available_kobo'],40000)
    def test_ready_ignores_pending(self):
        self.assertEqual(balances(10000,900000,0,0)['transfer_ready_kobo'],10000)
    def test_invalid_money(self):
        for v in (True,-1,'100',1.5,None):
            with self.assertRaises(ValueError):exposure(v,0,0)
    def test_binding(self):
        p={'withdrawal':1,'destination_digest':'a','bank':'058','evidence':'b','method':'bank_name_enquiry'}
        k=dict(withdrawal_id=1,digest='a',bank='058',evidence='b')
        self.assertTrue(verify_binding(p,**k))
        for change in ({'withdrawal_id':2},{'digest':'x'},{'bank':'057'},{'evidence':'x'}):self.assertFalse(verify_binding(p,**(k|change)))
        self.assertFalse(verify_binding(p|{'method':'student_statement'},**k))
