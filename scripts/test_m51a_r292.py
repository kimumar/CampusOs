import unittest
from datetime import datetime, timezone, timedelta
from accounts.opay_reversal_rules_m51a import reviewed_commercial_reversal

class CommercialReversalRules(unittest.TestCase):
    def setUp(self):
        self.b=dict(provider='opay',environment='live',route='direct',invoice=1,campaign='fixture',reference='opay_'+'a'*32,account='1',merchant='a'*64,amount_kobo=100000,method='transfer')
        self.s={**self.b,'order':'1234567','status':'SUCCESS','voided':False}
        t=datetime(2026,12,1,tzinfo=timezone.utc)
        self.kw=dict(order='1234567',case_id='case-1',kind='refund',amount=10000,occurred_at=t+timedelta(days=1),paid_at=t,bank_at=t+timedelta(days=2),bank_amount=-10000,report_digest='b'*64,bank_digest='c'*64,credit_digests=('d'*64,'e'*64))
    def call(self,**kw):return reviewed_commercial_reversal(self.b,self.s,**{**self.kw,**kw})
    def test_valid(self):
        r=self.call();self.assertEqual(r['invoice'],1);self.assertEqual(r['amount_kobo'],10000);self.assertEqual(r,self.call());self.assertLessEqual(len(r['case_token']),40)
    def test_wrong_debit(self):
        for n in (10000,-9999,-10001,True):
            with self.subTest(n=n),self.assertRaises(ValueError):self.call(bank_amount=n)
    def test_credit_evidence_reuse(self):
        with self.assertRaises(ValueError):self.call(bank_digest='d'*64)
    def test_same_evidence(self):
        with self.assertRaises(ValueError):self.call(bank_digest='b'*64)
    def test_bank_chronology(self):
        with self.assertRaises(ValueError):self.call(bank_at=self.kw['paid_at'])
    def test_wrong_order(self):
        with self.assertRaises(ValueError):self.call(order='7654321')
    def test_foreign_account(self):
        self.s['account']='2'
        with self.assertRaises(ValueError):self.call()
    def test_grouped_or_m15_blocked(self):
        self.b['route']='m15';self.s['route']='m15'
        with self.assertRaises(ValueError):self.call()
    def test_global_case_identity(self):
        r=self.call();self.b['invoice']=2;self.s['invoice']=2
        self.assertEqual(r['review_key'],self.call()['review_key']);self.assertNotEqual(r,self.call())
    def test_sandbox_blocked(self):
        self.b['environment']='sandbox';self.s['environment']='sandbox'
        with self.assertRaises(ValueError):self.call()
