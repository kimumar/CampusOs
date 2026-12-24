import unittest
from .checkout_rules_m01 import classify_receipt

class CheckoutRulesM01(unittest.TestCase):
    ref='cw_'+'a'*32
    def receipt(self,**kw):
        return dict(reference=self.ref,amount=30000,currency='NGN',customer={'email':'student@example.test'},domain='live',id=12,status='success')|kw
    def classify(self,**kw):
        return classify_receipt(self.receipt(**kw),self.ref,30000,'student@example.test',require_live=True)
    def test_success(self):self.assertEqual(self.classify(),'settled')
    def test_failed_unpaid_retryable(self):self.assertEqual(self.classify(status='failed',paid_at=None),'retryable')
    def test_ambiguous_statuses_never_release(self):
        for s in ('abandoned','pending','ongoing','processing','queued'):
            self.assertEqual(self.classify(status=s),'unresolved')
    def test_paid_failure_conflict(self):self.assertEqual(self.classify(status='failed',paid_at='2026-12-06T12:00:00Z'),'review')
    def test_unknown_reversed(self):
        for s in ('reversed','refunded','unknown',None):self.assertEqual(self.classify(status=s),'review')
    def test_identity_and_amount_mismatch(self):
        for bad in ({'reference':'other'},{'amount':100000},{'amount':True},{'currency':'USD'},{'customer':{}},{'customer':{'email':'other@example.test'}},{'domain':'test'},{'id':0},{'id':True}):
            self.assertEqual(self.classify(**bad),'review')
    def test_invalid_envelope(self):
        for data in (None,[],{},'success'):
            self.assertEqual(classify_receipt(data,self.ref,30000,'student@example.test',require_live=True),'review')
