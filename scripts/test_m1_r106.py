"""Portable tests for actual M1 input/digest helpers and source wiring.
Native persistence, SMTP, OIDC and Flutter tests are separate.
"""
import ast
import sys
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from accounts.auth_input_r106 import email_value,password_value,token_value,public_origin,verification_code_value,verification_digest

class Inputs(unittest.TestCase):
    def test_email_canonical(self): self.assertEqual(email_value('  Student@Example.COM '),'student@example.com')
    def test_email_malformed(self):
        for v in (None, [], {}, 10, 'not-an-email', 'abc @example.com','a\x00@example.com','a\ud800@example.com','a'*250+'@example.com'):
            self.assertEqual(email_value(v),'',repr(v))
    def test_password_bounds_and_exact_spaces(self):
        for v in (None,[],{},'', 'x'*1025,'\ud800'):self.assertFalse(password_value(v),repr(v))
        self.assertTrue(password_value(' x '));self.assertTrue(password_value('x'*1024))
    def test_token_bounds(self):
        for v in (None,[],{},'', 'a'*257, 'abc/def','x\n','é','\ud800','foo.bar'):self.assertFalse(token_value(v),repr(v))
        self.assertTrue(token_value('abc_12-def'))
    def test_https_origin(self):
        self.assertEqual(public_origin('https://campus.example/'),'https://campus.example')
        self.assertEqual(public_origin('http://10.0.0.1:8000/',True),'http://10.0.0.1:8000')
    def test_reject_untrusted_origins(self):
        for v in ('http://campus.example','https://','https://a@b','https://host/path','https://host?token=1','https://host#x','https://host\\@evil','https://host:abc','\x00https://host','https://host\n'):
            with self.subTest(v=v), self.assertRaises(ValueError):public_origin(v)
    def test_six_ascii_digits_only(self):
        self.assertTrue(verification_code_value('012345'))
        for v in (123456,'12345','1234567','１２３４５６','12345a','12345\n',None,{}):self.assertFalse(verification_code_value(v))
    def test_digest_is_bound_to_account_and_email(self):
        d=verification_digest('secret','uid','student@example.com','012345')
        self.assertEqual(len(d),64);self.assertEqual(d,verification_digest('secret','uid','STUDENT@example.com','012345'))
        for k,u,e,c in [('other','uid','student@example.com','012345'),('secret','uid2','student@example.com','012345'),('secret','uid','other@example.com','012345'),('secret','uid','student@example.com','012346')]:
            self.assertNotEqual(d,verification_digest(k,u,e,c))
    def test_digest_rejects_malformed_code(self):
        with self.assertRaises(ValueError):verification_digest('secret','uid','x@y','bad')

class Wiring(unittest.TestCase):
    def read(self,path):return (ROOT/path).read_text()
    def method(self,path,name):
        return next(x for x in ast.walk(ast.parse(self.read(path))) if isinstance(x,ast.FunctionDef) and x.name==name)
    def calls(self,path,name):return {getattr(n.func,'id',getattr(n.func,'attr','')) for n in ast.walk(self.method(path,name)) if isinstance(n,ast.Call)}
    def test_api_and_browser_share_atomic_activation(self):
        for p,n in [('backend/accounts/views.py','verify_code'),('backend/accounts/web_portal.py','verify')]:self.assertIn('activate_code',self.calls(p,n))
        self.assertIn('activate_link',self.calls('backend/accounts/views.py','verify_email'))
    def test_activation_consumption_and_trial_in_same_transaction(self):
        node=self.method('backend/accounts/verification.py','activate_code')
        self.assertIn('atomic',[getattr(x,'attr','') for x in node.decorator_list]);self.assertTrue({'select_for_update','check','activate_verified'}<=self.calls('backend/accounts/verification.py','activate_code'))
    def test_all_password_login_surfaces_have_shared_admission(self):
        for p,n,c in [('backend/accounts/views.py','login','reserve_password_attempt'),('backend/cwic/trust052.py','login','reserve_password_attempt'),('backend/accounts/web_portal.py','web_login','browser_admit'),('backend/accounts/partner_views.py','partner_login','browser_admit'),('backend/cwic/recovery055d.py','credentials','reserve_password_attempt'),('backend/accounts/admin.py','clean','browser_admit')]:self.assertIn(c,self.calls(p,n))
    def test_social_registration_uses_same_legal_proof(self):
        calls=self.calls('backend/cwic/trust052.py','oauth');self.assertTrue({'registration_proof','record_registration','locked'}<=calls)
        self.assertIn("business_config['registration_enabled']",self.read('backend/cwic/trust052.py'))
        self.assertIn("if(register)'legal_acknowledgements':legalAcknowledgements",self.read('mobile/lib/services/auth_api.dart'))
    def test_reset_browser_api_shared_delivery(self):
        for p,n in [('backend/accounts/views.py','request_password_reset'),('backend/accounts/web_portal.py','forgot_password')]:self.assertIn('send_reset_if_active',self.calls(p,n))
        self.assertIn('cw_forgot_password',self.read('backend/accounts/templates/accounts/campus_join.html'))
    def test_no_documentary_identity_new_auth_flows(self):
        for p in ('backend/accounts/auth_input_r106.py','backend/accounts/views.py','mobile/lib/screens/auth_screen.dart'):
            self.assertNotIn('upload_identity_document',self.read(p))
    def test_mobile_handles_pending_verification_and_delivery_failure(self):
        s=self.read('mobile/lib/screens/auth_screen.dart');self.assertIn("e.code=='email_verification_required'",s);self.assertIn("e.code=='verification_delivery_failed'",s);self.assertIn('await AuthApi.verify(uid.text.trim(),token.text.trim())',s)
