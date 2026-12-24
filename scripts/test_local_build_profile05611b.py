import base64
import json
from pathlib import Path
import tempfile
import unittest
from local_build_profile05611b import prepare, recover, normalise, ProfileError
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, PrivateFormat, NoEncryption

def b64(data): return base64.urlsafe_b64encode(data).decode().rstrip('=')
class BuildProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);(self.root/'backend').mkdir();(self.root/'backend/local_dev.sqlite3').touch()
        self.api='http://192.168.1.2:8000'
        key=Ed25519PrivateKey.generate();public=b64(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw));private=b64(key.private_bytes(Encoding.Raw,PrivateFormat.Raw,NoEncryption()))
        self.env={'CW_TRUST_ENABLED':'1','CWIC_CANDIDATE_ENABLED':'1','DJANGO_DEBUG':'1','DJANGO_ALLOWED_HOSTS':'localhost,192.168.1.2','CW_ENTITLEMENT_KEY_ID':'existing','CW_ENTITLEMENT_SIGNING_KEY':private,'BREVO_API_KEY':'secret-test-value'}
        self.profile={'root':str(self.root),'db':str(self.root/'backend/local_dev.sqlite3'),'port':8000,'python':str(self.root/'python'),'launcher':str(self.root/'launcher'),'key_id':'existing','public_key':public,'env':self.env}
        self.profile_path=self.root/'profile.json';self.active=self.root/'active.json';self.out=self.root/'public.json'
        self.active.write_text(json.dumps({'profile':str(self.profile_path),'python':self.profile['python'],'launcher':self.profile['launcher']}))
    def run_prepare(self, candidates=(), explicit=False):
        self.profile_path.write_text(json.dumps(self.profile));prepare(self.active,self.root,self.api,candidates,self.out,explicit)
        return json.loads(self.out.read_text())
    def test_recovery_only_exports_public_configuration(self):
        result=self.run_prepare();self.assertEqual(result['CW_TRUST_CLIENT'],'true');self.assertEqual(result['CW_NATIVE_DEVICE_KEY'],'true');self.assertEqual(result['CW_ENTITLEMENT_PUBLIC_KEY'],self.profile['public_key']);self.assertEqual(result['API_BASE_URL'],self.api);self.assertNotIn(self.env['CW_ENTITLEMENT_SIGNING_KEY'],self.out.read_text());self.assertNotIn('BREVO_API_KEY',result)
    def test_wrong_explicit_config_fails_closed(self):
        f=self.root/'defines.json';f.write_text(json.dumps({'CW_TRUST_CLIENT':'false'}))
        with self.assertRaises(ValueError):self.run_prepare([f],True)
        self.assertFalse(self.out.exists())
    def test_strict_flags_not_downgraded(self):
        self.env['CW_REQUEST_PROOF_REQUIRED']='1'
        with self.assertRaises(ValueError):self.run_prepare()
    def test_wrong_lan_refused(self):
        self.api='http://192.168.1.99:8000'
        with self.assertRaises(ValueError):self.run_prepare()
    def test_key_mismatch_refused(self):
        self.profile['public_key']='A'*43
        with self.assertRaises(ValueError):self.run_prepare()
    def test_explicit_public_defines_preserve_extra_flags(self):
        d=recover(self.profile);d.update(CW_BROWSER_GOOGLE=True, CW_GOOGLE_SERVER_CLIENT_ID='public-client-id');f=self.root/'defines.json';f.write_text(json.dumps(d));out=self.run_prepare([f],True);self.assertEqual(out['CW_BROWSER_GOOGLE'],'true');self.assertEqual(out['CW_GOOGLE_SERVER_CLIENT_ID'],'public-client-id')
    def test_unknown_keys_rejected(self):
        d=recover(self.profile);d['PAYSTACK_SECRET_KEY']='never';self.assertRaises(ValueError,normalise,d,self.env,self.profile,self.api)
    def test_conflicting_api_origin_rejected(self):
        d=recover(self.profile);d['API_BASE_URL']='http://192.168.1.3:8000';self.assertRaises(ValueError,normalise,d,self.env,self.profile,self.api)
    def test_installer_blocks_live_integration_on_any_validation_failure(self):
        text=(Path(__file__).parent/'Install-CampusWalk-05611B.ps1').read_text();gate=text.index('if ($ValidationFailures.Count -gt 0)');self.assertLess(text.index("'Complete Flutter test suite'"),gate);self.assertLess(text.index("'Android debug APK build'"),gate);self.assertLess(gate,text.index('    Create-Backup $patchFiles'));self.assertLess(gate,text.index('    Apply-Patch $patchFiles'));self.assertIn('--dart-define-from-file=$publicDefines',text)
    def test_autolan_rebind_preserves_trust_and_rejects_foreign_origin(self):
        old='192.168.1.2';new='192.168.1.99';self.env['CW_PHONE_FACING_LAN_IP']=old
        d=recover(self.profile);d.update(API_BASE_URL=self.api,CW_BROWSER_GOOGLE=True,CW_GOOGLE_SERVER_CLIENT_ID='public-client-id')
        f=self.root/'defines.json';f.write_text(json.dumps(d));self.profile_path.write_text(json.dumps(self.profile));original=self.profile_path.read_bytes()
        prepare(self.active,self.root,'http://'+new+':8000',[f],self.out,True,previous_ip=old)
        out=json.loads(self.out.read_text());self.assertEqual(out['API_BASE_URL'],'http://'+new+':8000');self.assertEqual(out['CW_BROWSER_GOOGLE'],'true');self.assertEqual(out['CW_ENTITLEMENT_PUBLIC_KEY'],self.profile['public_key']);self.assertEqual(self.profile_path.read_bytes(),original)
        d['API_BASE_URL']='https://unrelated.example';f.write_text(json.dumps(d))
        with self.assertRaises(ProfileError):prepare(self.active,self.root,'http://'+new+':8000',[f],self.out,True,previous_ip=old)
    def test_missing_runtime_descriptor_is_safe_diagnostic(self):
        self.active.unlink()
        with self.assertRaisesRegex(ProfileError,'Active runtime descriptor is missing'):
            self.run_prepare()
    def test_missing_profile_fields_are_identified(self):
        del self.profile['root']
        with self.assertRaisesRegex(ProfileError,'lacks project, database'):
            self.run_prepare()
    def test_wrong_database_has_specific_diagnostic(self):
        self.profile['db']=str(self.root/'other.sqlite3')
        with self.assertRaisesRegex(ProfileError,'not the expected local_dev.sqlite3'):
            self.run_prepare()
    def test_rejected_candidate_diagnostic_never_echoes_secret(self):
        f=self.root/'bad.json';f.write_text(json.dumps({'secret':'do-not-echo'}))
        self.profile_path.write_text(json.dumps(self.profile));messages=[]
        prepare(self.active,self.root,self.api,[f],self.out,diagnostic=messages.append)
        self.assertIn('candidate 1 rejected',messages[0]);self.assertNotIn('do-not-echo',' '.join(messages))
    def test_profile_only_and_mandatory_profile_gate_precede_validation(self):
        text=(Path(__file__).parent/'Install-CampusWalk-05611B.ps1').read_text()
        gate=text.index("Invoke-Checked $python $profileArgs")
        self.assertLess(gate,text.index('if ($ProfileOnly)'))
        self.assertLess(text.index('if ($ProfileOnly)'),text.index('Full offline engineering and Windows exclusive-handle acceptance suite'))
        self.assertNotIn('& $Guard -Action Pause',text)
if __name__=='__main__':unittest.main()
