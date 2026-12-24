import unittest
from .payout_destination_m01 import destination,matches,remaining_commission

class PayoutDestinationRules(unittest.TestCase):
    secret='synthetic-key-at-least-thirty-two-bytes'
    def test_mask_and_binding(self):
        digest,last4=destination(self.secret,1,'058','0012345678')
        self.assertEqual(last4,'5678');self.assertEqual(len(digest),64)
        self.assertTrue(matches(digest,self.secret,1,'058','0012345678'))
        for user,bank,number in [(2,'058','0012345678'),(1,'057','0012345678'),(1,'058','0012345679')]:
            self.assertFalse(matches(digest,self.secret,user,bank,number))
    def test_invalid_destination(self):
        for bank,number in [('x','0012345678'),('058','123'),('058',1234567890),('058','１２３４５６７８９０')]:
            with self.assertRaises(ValueError):destination(self.secret,1,bank,number)
        with self.assertRaises(ValueError):destination('short',1,'058','1234567890')
    def test_partial_full_refund(self):
        self.assertEqual(remaining_commission(20000,100000,25000),15000)
        self.assertEqual(remaining_commission(20000,100000,100000),0)
        self.assertEqual(remaining_commission(5000,30000,1),4999)
    def test_invalid_refunds_fail_closed(self):
        for args in [(20000,100000,100001),(20000,0,0),(20000,100000,-1),(True,100000,0),(20000,10000,0)]:self.assertEqual(remaining_commission(*args),0)
