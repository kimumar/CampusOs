import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from config.launch_contract_m08 import blockers, REQUIRED_SWITCHES, DISABLED_SWITCHES
from release_android_m08 import validate_defines,validate_manifest,verify_signer

class LaunchTests(unittest.TestCase):
    def env(self):return dict.fromkeys(REQUIRED_SWITCHES,'1')|{'CW_LAUNCH_PROFILE':'free_first','CAMPUS_WALK_PUBLIC_URL':'https://api.campuswalk.net','FRONTEND_URL':'https://campuswalk.net'}
    def test_accepted_profile(self):self.assertEqual(blockers(self.env()),[])
    def test_every_required_flag_fails_closed(self):
        for flag in REQUIRED_SWITCHES:self.assertTrue(blockers(self.env()|{flag:'0'}),flag)
    def test_every_payment_and_optional_gate_fails_closed(self):
        for flag in DISABLED_SWITCHES:self.assertTrue(blockers(self.env()|{flag:'1'}),flag)
    def test_no_private_or_cleartext_api(self):
        for url in ('http://campuswalk.net','https://127.0.0.1','https://192.168.1.2','https://api.campuswalk.net/path','https://user@campuswalk.net','https://campuswalk.invalid'):
            self.assertTrue(blockers(self.env()|{'CAMPUS_WALK_PUBLIC_URL':url}),url)
    def test_unapproved_policy(self):self.assertTrue(blockers(self.env()|{'CW_STUDENT_CASH_REFERRALS':'all'}))
    def test_autopilot_supervisor_wired_and_stopped(self):
        compose=(ROOT/'deploy048/compose.yml').read_text();deploy=(ROOT/'deploy048/deploy.sh').read_text()
        self.assertIn('cwic_autopilot, --loop',compose);self.assertIn('cwic_supervise_m08, --loop',compose);self.assertIn('stop worker autopilot supervisor',deploy)
    def test_public_deletion_route(self):self.assertIn('path("account-deletion/", legal_views056.account_deletion', (ROOT/'backend/config/urls.py').read_text())

class AndroidTests(unittest.TestCase):
    def defines(self):return {'API_BASE_URL':'https://api.campuswalk.net','CW_TRUST_CLIENT':'true','CW_NATIVE_DEVICE_KEY':'true','CW_REQUEST_PROOF':'true','CW_ENTITLEMENT_KEY_ID':'test','CW_ENTITLEMENT_PUBLIC_KEY':'a'*43}
    def test_public_defines(self):self.assertTrue(validate_defines(self.defines()))
    def test_no_secret_or_external_steering(self):
        for x in ({'PAYSTACK_SECRET_KEY':'private'},{'SUBSCRIPTION_EXTERNAL_CHECKOUT':'true'},{'API_BASE_URL':'http://campuswalk.net'},{'CW_REQUEST_PROOF':'false'}):
            with self.assertRaises(ValueError):validate_defines(self.defines()|x)
    def test_manifest_identity_and_flags(self):
        xml='<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.example.campusos_mobile" android:versionCode="42"><uses-sdk android:targetSdkVersion="36"/><application android:allowBackup="false" android:usesCleartextTraffic="false"><meta-data android:name="com.google.android.play.billingclient.version" android:value="8.0.0"/></application></manifest>'
        self.assertTrue(validate_manifest(xml,42))
        for wrong in (xml.replace('42','41'),xml.replace('com.example.campusos_mobile','wrong'),xml.replace('android:allowBackup="false"','android:allowBackup="true"'),xml.replace('<application','<application android:debuggable="true"')):
            with self.assertRaises(ValueError):validate_manifest(wrong,42)
    def test_upload_cert(self):
        cert='Signer #1:\n SHA256: '+':'.join(['AA']*32)+'\n';self.assertTrue(verify_signer(cert,'a'*64))
        for raw,expected in ((cert,'b'*64),(cert+cert,'a'*64),('no signer','a'*64)):
            with self.assertRaises(ValueError):verify_signer(raw,expected)
