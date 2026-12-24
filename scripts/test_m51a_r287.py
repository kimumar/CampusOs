import unittest
from accounts.opay_contract_m51a import Quote,OPayContractError,PaymentStatus
from accounts.opay_checkout_rules_m51a import live_commercial_binding,merchant_digest,recovery_order,reconcile_transition

class LiveCommercialRules(unittest.TestCase):
    def setUp(self):
        self.q=Quote('opay_'+'b'*32,700000,'account-1','transfer')
        self.kw=dict(campaign='campaign-1',invoice=7,route='direct',account='account-1',amount_kobo=700000,quote=self.q,merchant='12345')
    def test_no_bank_or_refund_claim(self):
        p=live_commercial_binding(**self.kw)
        self.assertEqual((p['environment'],p['provider']),('live','opay'))
        self.assertNotIn('fee_kobo',p);self.assertNotIn('paid_at',p);self.assertNotIn('refund',p)
    def test_sandbox_merchant_identity_separation(self):
        self.assertNotEqual(live_commercial_binding(**self.kw)['merchant'],merchant_digest('12345'))
    def test_account_amount_mismatch(self):
        for values in ({'account':'other'},{'amount_kobo':1},{'amount_kobo':True}):
            with self.subTest(values=values),self.assertRaises(OPayContractError):live_commercial_binding(**(self.kw|values))
    def test_invoice_and_route_change_are_distinct(self):
        base=live_commercial_binding(**self.kw)
        for values in ({'invoice':8},{'route':'m15'},{'campaign':'other'},{'merchant':'99999'}):
            self.assertNotEqual(base,live_commercial_binding(**(self.kw|values)))
    def test_invalid_route_and_invoice(self):
        for values in ({'invoice':0},{'route':'sponsor'},{'merchant':''}):
            with self.assertRaises(OPayContractError):live_commercial_binding(**(self.kw|values))
    def test_foreign_order_and_late_adverse_evidence(self):
        status=PaymentStatus(self.q.reference,'1234567',700000,'SUCCESS',False)
        with self.assertRaises(OPayContractError):recovery_order(status,self.q,{'reference':self.q.reference,'transactionId':'9999999','amount':'700000','currency':'NGN'})
        self.assertEqual(reconcile_transition('verified','review',superseded=True),'review')
