import unittest,copy
from .paystack_renewal_rules_m01 import verify_invoice

class RenewalEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.data={'domain':'test','paid':True,'status':'success','amount':100000,'invoice_code':'INV_fixture','subscription':{'subscription_code':'SUB_fixture'},'transaction':{'reference':'renewal-fixture'},'period_start':'2026-12-06T00:00:00Z','period_end':'2027-01-06T00:00:00Z'}
        self.customer={'email':'student@example.test','customer_code':'CUS_fixture'}
        self.sub={'domain':'test','subscription_code':'SUB_fixture','customer':dict(self.customer),'plan':{'plan_code':'PLN_fixture','amount':100000,'currency':'NGN','interval':'monthly'}}
        self.receipt={'domain':'test','status':'success','amount':100000,'currency':'NGN','reference':'renewal-fixture','customer':dict(self.customer)}
    def checked(self):return verify_invoice(self.data,self.sub,self.receipt,email='student@example.test',plan_code='PLN_fixture',expected_code='SUB_fixture')
    def test_correct_evidence(self):self.assertEqual(self.checked()['reference'],'renewal-fixture')
    def test_not_paid(self):
        self.data['paid']=False
        with self.assertRaises(ValueError):self.checked()
    def test_live_rejected(self):
        self.receipt['domain']='live'
        with self.assertRaises(ValueError):self.checked()
    def test_wrong_customer(self):
        self.receipt['customer']['customer_code']='CUS_other'
        with self.assertRaises(ValueError):self.checked()
    def test_wrong_amount(self):
        self.sub['plan']['amount']=30000
        with self.assertRaises(ValueError):self.checked()
    def test_wrong_period(self):
        self.data['period_end']='2027-02-06T00:00:00Z'
        with self.assertRaises(ValueError):self.checked()
