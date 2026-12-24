import hashlib
import hmac
import json
import unittest
from accounts.payment_guard034 import receipt_matches, webhook_reference
from accounts.cv_pdf034 import build_cv_pdf

class PaymentGuardTests(unittest.TestCase):
    def setUp(self):
        self.ref='cw_'+'a'*32
        self.data={'status':'success','reference':self.ref,'currency':'NGN','amount':100000,'customer':{'email':'student@example.com'}}
    def test_valid_receipt(self):
        self.assertTrue(receipt_matches(self.data,self.ref,100000,'Student@example.com'))
    def test_mismatches(self):
        for changes in ({'amount':100001},{'amount':100000.0},{'currency':'USD'},{'reference':'wrong'},{'status':'failed'},{'customer':[]},{'customer':{'email':'other@example.com'}}):
            with self.subTest(changes=changes):
                self.assertFalse(receipt_matches(dict(self.data,**changes),self.ref,100000,'student@example.com'))
    def signed(self,payload):
        body=json.dumps(payload).encode(); return body,hmac.new(b'test',body,hashlib.sha512).hexdigest(),'test'
    def test_signed_charge(self):
        self.assertEqual(webhook_reference(*self.signed({'event':'charge.success','data':{'reference':self.ref}})),self.ref)
    def test_invalid_signature(self):
        for sig in ('bad','é'):
            with self.assertRaises(PermissionError):webhook_reference(b'{}',sig,'test')
    def test_malformed_signed_body(self):
        for payload in ([],{'event':'charge.success','data':[]},{'event':'charge.success','data':{'reference':123}}):
            with self.assertRaises(ValueError):webhook_reference(*self.signed(payload))
    def test_non_campus_events(self):
        self.assertIsNone(webhook_reference(*self.signed({'event':'charge.success','data':{'reference':'other'}})))
        self.assertIsNone(webhook_reference(*self.signed({'event':'refund.processed'})))

class CVPDFTests(unittest.TestCase):
    def test_pdf_and_markup(self):
        result=build_cv_pdf({'name':'Ada & Co <example>','target_role':'Junior Tester','skills':'Python\nSQL','projects':'A'*1500})
        self.assertTrue(result.startswith(b'%PDF-'))
        self.assertTrue(result.rstrip().endswith(b'%%EOF'))
    def test_multipage(self):
        result=build_cv_pdf({'name':'Ada','target_role':'Researcher','projects':'\n'.join(['Testing project']*90)})
        self.assertIn(b'/Count 3',result) if b'/Count 3' in result else self.assertIn(b'/Count 2',result)
