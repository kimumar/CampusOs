import sys,unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from accounts.opay_bank_rules_m51a import reviewed_credit

class ReviewedBankCredit(unittest.TestCase):
    def setUp(self):
        self.b={'provider':'opay','environment':'live','reference':'opay_'+'a'*32,'amount_kobo':700000,'account':'a','invoice':1,'route':'direct'}
        self.s={**self.b,'order':'1234567','status':'SUCCESS','voided':False}
        t=datetime(2026,1,1,tzinfo=timezone.utc)
        self.kw=dict(order='1234567',gross=700000,fee=10000,net=690000,statement_net=690000,paid_at=t,reserved_at=t,statement_at=t+timedelta(days=1),report_digest='a'*64,bank_digest='b'*64)
    def call(self,**kw):return reviewed_credit(self.b,self.s,**{**self.kw,**kw})
    def test_exact_credit(self):
        r=self.call();self.assertEqual((r['provider'],r['fee_kobo'],r['net_kobo']),('opay',10000,690000))
    def test_bad_amounts(self):
        for bad in ({'gross':699999},{'fee':-1},{'fee':True},{'net':1},{'statement_net':1},{'fee':700000}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):self.call(**bad)
    def test_wrong_order(self):
        with self.assertRaises(ValueError):self.call(order='7654321')
    def test_adverse_readback(self):
        self.s['voided']=True
        with self.assertRaises(ValueError):self.call()
    def test_sandbox(self):
        self.b['environment']='sandbox'
        with self.assertRaises(ValueError):self.call()
    def test_reused_evidence(self):
        with self.assertRaises(ValueError):self.call(bank_digest='a'*64)
    def test_invalid_evidence(self):
        with self.assertRaises(ValueError):self.call(report_digest='no')
    def test_chronology(self):
        with self.assertRaises(ValueError):self.call(paid_at=self.kw['statement_at']+timedelta(seconds=1))
    def test_other_invoice(self):
        self.s['invoice']=2
        with self.assertRaises(ValueError):self.call()
if __name__=='__main__':unittest.main()
