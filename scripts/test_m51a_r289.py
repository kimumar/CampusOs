import unittest
from datetime import datetime, timezone, timedelta
from accounts.opay_reversal_rules_m51a import reviewed_reversal

class ReviewedReversal(unittest.TestCase):
    def setUp(self):
        self.b={'environment':'live','reference':'opay_'+'a'*32,'account':'1','merchant':'a'*64,'payment':1,'amount_kobo':70000,'method':'transfer'}
        self.s={**self.b,'order':'1234567','status':'SUCCESS','voided':False}
        t=datetime(2026,12,1,tzinfo=timezone.utc)
        self.kw=dict(order='1234567',case_id='case-1',kind='refund',amount=10000,occurred_at=t+timedelta(days=1),verified_at=t,report_digest='b'*64,clearing_digest='c'*64)
    def call(self,**kw):return reviewed_reversal(self.b,self.s,**{**self.kw,**kw})
    def test_exact_case(self):
        r=self.call();self.assertEqual(r['amount_kobo'],10000);self.assertEqual(r['payment'],1);self.assertEqual(r,self.call())
    def test_case_identity_global_for_merchant(self):
        r=self.call();self.b['payment']=2;self.s['payment']=2;self.assertEqual(r['reference'],self.call()['reference']);self.assertNotEqual(r,self.call())
    def test_wrong_order(self):
        with self.assertRaises(ValueError):self.call(order='1234568')
    def test_invalid_amount(self):
        for a in (0,-1,70001,True,100.0):
            with self.subTest(a=a),self.assertRaises(ValueError):self.call(amount=a)
    def test_nonfinal_original(self):
        self.s['voided']=True
        with self.assertRaises(ValueError):self.call()
    def test_foreign_account(self):
        self.s['account']='2'
        with self.assertRaises(ValueError):self.call()
    def test_sandbox(self):
        self.b['environment']='sandbox';self.s['environment']='sandbox'
        with self.assertRaises(ValueError):self.call()
    def test_invalid_final_case(self):
        for kw in ({'case_id':''},{'case_id':'\n'},{'kind':'pending'}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.call(**kw)
    def test_evidence_independence(self):
        for kw in ({'clearing_digest':'b'*64},{'report_digest':'bad'}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.call(**kw)
    def test_chronology(self):
        for t in (self.kw['verified_at']-timedelta(seconds=1),datetime(2026,12,2)):
            with self.subTest(t=t),self.assertRaises(ValueError):self.call(occurred_at=t)
