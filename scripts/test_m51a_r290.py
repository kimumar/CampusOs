import unittest
from datetime import datetime, timezone, timedelta
from accounts.opay_bank_rules_m51a import reviewed_subscription_credit

class SubscriptionBankRules(unittest.TestCase):
    def setUp(self):
        self.b=dict(environment='live',payment=3,reference='opay_'+'a'*32,account='17',merchant='f'*64,method='transfer',amount_kobo=70000)
        self.s={**self.b,'order':'1234567','status':'SUCCESS','voided':False}
        t=datetime(2026,1,1,tzinfo=timezone.utc)
        self.kw=dict(order='1234567',gross=70000,fee=1000,net=69000,statement_net=69000,verified_at=t,statement_at=t+timedelta(days=1),report_digest='a'*64,bank_digest='b'*64)
    def call(self,**kw):return reviewed_subscription_credit(self.b,self.s,**{**self.kw,**kw})
    def test_exact(self):
        p=self.call();self.assertEqual((p['payment'],p['account'],p['fee_kobo'],p['net_kobo']),(3,'17',1000,69000))
    def test_wrong_amount(self):
        for kw in ({'gross':70001},{'fee':True},{'fee':-1},{'net':1},{'statement_net':1}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.call(**kw)
    def test_other_account(self):
        self.s['account']='18'
        with self.assertRaises(ValueError):self.call()
    def test_other_payment(self):
        self.s['payment']=4
        with self.assertRaises(ValueError):self.call()
    def test_other_order(self):
        with self.assertRaises(ValueError):self.call(order='7654321')
    def test_sandbox(self):
        self.b['environment']='sandbox';self.s['environment']='sandbox'
        with self.assertRaises(ValueError):self.call()
    def test_void(self):
        self.s['voided']=True
        with self.assertRaises(ValueError):self.call()
    def test_early_bank(self):
        with self.assertRaises(ValueError):self.call(statement_at=self.kw['verified_at']-timedelta(microseconds=1))
    def test_independent_evidence(self):
        with self.assertRaises(ValueError):self.call(bank_digest=self.kw['report_digest'])
    def test_invoice_confusion(self):
        self.b['invoice']=3;self.s['invoice']=3
        with self.assertRaises(ValueError):self.call()
