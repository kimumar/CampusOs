import unittest
from pathlib import Path
from accounts.advance_residual_r102 import residual,recognition_amount,totals
from accounts.commercial_collection_rules_m15 import collection_lines,refund_lines
from release_android_m08 import validate_defines,verify_signer

ROOT=Path(__file__).resolve().parents[1]

class Residual(unittest.TestCase):
    def test_partial_return_recognition(self):
        self.assertEqual(recognition_amount(100000,[10000,15000],1000,75000),75000)
        reward,lines=collection_lines(75000,1500,74000)
        self.assertEqual(reward,11100)
        earned=[('deferred_revenue' if a=='bank' else a,d,c) for a,d,c in lines]
        self.assertFalse(any(a=='bank' for a,d,c in earned))
        self.assertEqual(sum(d-c for a,d,c in earned),0)
        reverse,_=refund_lines(75000,reward,0,0,10000)
        self.assertEqual(reverse,1480)
    def test_totals_and_full_return(self):
        self.assertEqual(residual(100,[30,70]),0)
        self.assertEqual(totals(100000,25000,75000,10000),dict(received=100000,returned=35000,recognized=75000,unearned_returned=25000,earned_refunded=10000,deferred=0,net_recognized=65000))
        self.assertEqual(totals(100,20,30,5)['deferred'],50)
    def test_reject_inexact_and_invalid(self):
        for args in ((100,[10],0,100),(100,[100],0,1),(100,[95],5,5),(100,[101],0,1),(100,[True],0,99),(100,[20,-1],0,81)):
            with self.subTest(args=args),self.assertRaises(ValueError):recognition_amount(*args)
        for args in ((100,30,80,0),(100,20,30,31),(100,True,10,0)):
            with self.assertRaises(ValueError):totals(*args)
    def test_consumer_wiring(self):
        read=lambda p:(ROOT/p).read_text()
        self.assertIn('recognition_amount',read('backend/accounts/commercial_advance_r66.py'))
        self.assertIn('s.amount_kobo if s else',read('backend/accounts/grouped_reversal_r72.py'))
        self.assertIn('Unearned return must precede recognition',read('backend/accounts/zero_m15_r79.py'))
        self.assertIn('Original commission liability missing',read('backend/accounts/commercial_collection_m15.py'))
        self.assertIn('Remaining deferred',read('backend/accounts/templates/accounts/commercial_owner_r64.html'))

class Play(unittest.TestCase):
    def test_origin(self):
        base={'API_BASE_URL':'https://api.example.com','CW_TRUST_CLIENT':True,'CW_NATIVE_DEVICE_KEY':True,'CW_REQUEST_PROOF':True,'CW_ENTITLEMENT_KEY_ID':'test','CW_ENTITLEMENT_PUBLIC_KEY':'a'*43,'CW_GOOGLE_LIVE_BILLING':True}
        self.assertTrue(validate_defines(base))
        for url in ('https://foo..com','https://-bad.com','https://foo.com.','https://127.1','https://127.0.0.1','https://user@api.example.com','https://api.example.com/path','https://test.local'):
            with self.subTest(url=url),self.assertRaises(ValueError):validate_defines({**base,'API_BASE_URL':url})
    def test_signer(self):
        fp='ab'*32;report='Signer #1:\nCertificate #1:\n SHA256: '+fp+'\n'
        self.assertTrue(verify_signer(report,fp))
        for raw in (report+'Signer #2:\n SHA256: '+fp,report.replace(fp,'cd'*32),'SHA256: '+fp):
            with self.assertRaises(ValueError):verify_signer(raw,fp)
