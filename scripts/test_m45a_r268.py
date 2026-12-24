"""Residual M45A deterministic contract tests; ORM/native cases separate."""
import unittest
from datetime import datetime, timezone,timedelta
from types import SimpleNamespace
from accounts.payment_guard034 import historical_payment_witness
from accounts.commerce_rules_m01 import legacy_commission_allowed
from accounts.commerce_closure_rules_m01 import contiguous_invoice
from accounts.promotion_rules_m15 import charged_refund_credit

class ResidualFinancialTests(unittest.TestCase):
    def setUp(self):
        self.at=datetime(2026,12,14,tzinfo=timezone.utc)
        self.p=SimpleNamespace(pk=1,user_id=2,user=SimpleNamespace(email='fixture@example.invalid'),external_reference='cw_'+'a'*32,plan='monthly',amount_ngn=300,quoted_amount_ngn=300,pricing_basis='intro',verified=True,verified_at=self.at,service_starts_at=self.at,service_ends_at=self.at+timedelta(days=30))
    def test_missing_receipt_witness_not_equivalent_to_present_receipt(self):
        old=historical_payment_witness(self.p)
        row=SimpleNamespace(pk=3,payment_id=1,user_id=2,reference=self.p.external_reference,amount_kobo=30000,state='verified',checked_at=self.at,provider='paystack',sandbox=False,payment=self.p)
        self.assertNotEqual(old,historical_payment_witness(self.p,row))
        self.p.user.email='changed@example.invalid'
        self.assertNotEqual(old,historical_payment_witness(self.p))
    def test_missing_receipt_does_not_allow_unverified_or_bad_amount(self):
        for bad in ({'verified':False},{'verified_at':None},{'amount_ngn':0},{'amount_ngn':True},{'external_reference':''}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):historical_payment_witness(SimpleNamespace(**(vars(self.p)|bad)))
    def test_cross_provider_caps_and_replay(self):
        rows=[('paystack-1',4,1,5000,None),('google-2',4,2,20000,None),('paystack-3',4,3,20000,None)]
        self.assertTrue(legacy_commission_allowed(rows,'google-4',4,4,20000))
        rows.append(('google-4',4,4,20000,None))
        self.assertTrue(legacy_commission_allowed(rows,'google-4',4,4,20000))
        self.assertFalse(legacy_commission_allowed(rows,'paystack-4',4,4,20000))
        self.assertFalse(legacy_commission_allowed(rows,'google-5',4,5,20000))
    def test_conflicting_prior_entries_even_on_replay(self):
        base=[('paystack-1',4,1,5000,None)]
        for conflict in [('google-1',4,1,5000,None),('google-2',4,2,20000,7),('google-2',5,2,20000,None),('google-2',4,2,25000,None)]:
            self.assertFalse(legacy_commission_allowed(base+[conflict],'paystack-1',4,1,5000))
    def test_refund_removes_renewal_anchor_and_cumulative_discount(self):
        anchor=self.p.service_ends_at
        args=dict(paid=anchor,earliest=anchor,now=anchor,previous_end=anchor)
        self.assertTrue(contiguous_invoice(**args,paid_until=anchor))
        self.assertFalse(contiguous_invoice(**args,paid_until=self.at))
        delta,target=charged_refund_credit(70000,10000,60000,30000,0)
        self.assertEqual((delta,target),(5000,5000))
        self.assertEqual(charged_refund_credit(70000,10000,60000,30000,target),(0,target))
        with self.assertRaises(ValueError):charged_refund_credit(70000,10000,60000,20000,target)
