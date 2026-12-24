import unittest
import test_m51a_r292 as prior

class M15ReversalRules(unittest.TestCase):
    def setUp(self):
        self.fixture=prior.CommercialReversalRules();self.fixture.setUp()
        self.fixture.b['route']='m15';self.fixture.s['route']='m15'
    def test_explicit_standalone_m15_review(self):
        r=self.fixture.call(allow_m15=True)
        self.assertEqual(r['amount_kobo'],10000)
        self.assertEqual(r['campaign'],'fixture')
    def test_default_m15_rejected(self):
        with self.assertRaises(ValueError):self.fixture.call()
    def test_wrong_bank_debit(self):
        with self.assertRaises(ValueError):self.fixture.call(allow_m15=True,bank_amount=-9999)
    def test_report_reuse(self):
        with self.assertRaises(ValueError):self.fixture.call(allow_m15=True,report_digest='d'*64)
    def test_foreign_m15_invoice(self):
        self.fixture.s['invoice']=2
        with self.assertRaises(ValueError):self.fixture.call(allow_m15=True)
    def test_sandbox_m15_rejected(self):
        self.fixture.b['environment']=self.fixture.s['environment']='sandbox'
        with self.assertRaises(ValueError):self.fixture.call(allow_m15=True)
    def test_unrecognised_route(self):
        self.fixture.b['route']=self.fixture.s['route']='grouped'
        with self.assertRaises(ValueError):self.fixture.call(allow_m15=True)
    def test_cross_domain_case_identity(self):
        m15=self.fixture.call(allow_m15=True)
        self.fixture.b['route']=self.fixture.s['route']='direct'
        self.assertEqual(m15['review_key'],self.fixture.call()['review_key'])
