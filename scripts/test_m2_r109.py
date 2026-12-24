"""Portable behavior and integration contracts. Not a native build or ORM test."""
import ast,unittest,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from cwic.restore_rules_r109 import b64,decode,validate_config
from cwic.trust_primitives052 import challenge_bytes,check_proof,device_id
from cwic.signing import b64 as trust_b64
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

def read(p):return (ROOT/p).read_text(encoding='utf-8')
def fn(p,n):
    s=read(p);return ast.get_source_segment(s,next(x for x in ast.walk(ast.parse(s)) if isinstance(x,ast.FunctionDef) and x.name==n))
class RestoreRules(unittest.TestCase):
    def test_encoding_canonical_round_trip(self):
        for raw in (b'x',b'abc',bytes(range(32)),bytes(range(255))): self.assertEqual(decode(b64(raw)),raw)
        for raw in ('','a','AB','a===','a+b','a/b','x'*1025,None):
            with self.subTest(raw=raw),self.assertRaises(ValueError):decode(raw)
    def test_configuration_fails_closed(self):
        args=('api.example.org','android:apk-key-hash:'+b64(bytes(range(32))),'com.example.campuswalk')
        yes=dict(trusted=True,proof=True,enabled=True)
        self.assertEqual(validate_config(*args,**yes),args[:2])
        for flag in yes:self.assertIsNone(validate_config(*args,**{**yes,flag:False}))
        for invalid in ('http://api.example.org','localhost','api.example.org/path','api.example.org:443'):
            self.assertIsNone(validate_config(invalid,*args[1:],**yes))
        self.assertIsNone(validate_config(args[0],'https://api.example.org',args[2],**yes))
        self.assertIsNone(validate_config(*args[:2],'bad package',**yes))
    def test_new_device_proof_cannot_replay_as_logout(self):
        key=Ed25519PrivateKey.generate();public=trust_b64(key.public_key().public_bytes_raw());nonce=trust_b64(bytes(32));binding='a'*64
        sig=trust_b64(key.sign(challenge_bytes('restore_get',nonce,public,binding)))
        check_proof(public,sig,'restore_get',nonce,binding)
        for purpose,b in [('logout',binding),('restore_get','b'*64)]:
            with self.assertRaises(ValueError):check_proof(public,sig,purpose,nonce,b)
    def test_restore_challenge_and_account_checks_precede_session(self):
        s=fn('backend/cwic/restore_r109.py','get_finish')
        for term in ('consume(request.data','row.source_session.revoked_at','row.device.revoked_at','row.account_marker','userHandle','verify_authentication_response(credential='):
            self.assertLess(s.index(term),s.index('tokens=start_session'))
        self.assertLess(s.index('tokens=start_session'),s.index('row.revoked_at=timezone.now()'))
    def test_server_creation_requires_secure_authenticated_session(self):
        s=fn('backend/cwic/restore_r109.py','create_finish')
        self.assertIn('request.is_secure()',s)
        self.assertLess(s.index('use_challenge('),s.index('verify_registration_response(credential='))
        self.assertLess(s.index('select_for_update().get'),s.index('Credential.objects.create'))
        self.assertIn('source_session=row',s)
    def test_scope_and_revocation_hooks(self):
        s=read('backend/cwic/trust052.py')
        self.assertIn('account_marker(u)',s);self.assertIn('device__user=u',s)
        self.assertIn('revoke_restore(u, s.device)',s);self.assertIn('revoke_restore(user,d)',s)
        self.assertIn('AndroidRestoreCredentialR109.objects.using(using)',read('backend/accounts/models.py'))
        self.assertIn('revoke_restore(user)',read('backend/cwic/recovery055d.py'))
        self.assertIn('revoke_restore(user)',read('backend/cwic/incident_actions055h.py'))
    def test_native_restore_is_not_raw_token_backup(self):
        s=read('mobile/android/app/src/main/kotlin/com/example/campusos_mobile/CampusRestoreR109.kt')
        for term in ('CreateRestoreCredentialRequest','GetRestoreCredentialOption','TYPE_CLEAR_RESTORE_CREDENTIAL','noBackupFilesDir','E2eeUnavailableException'):self.assertIn(term,s)
        self.assertIn('android:allowBackup="false"',read('mobile/android/app/src/main/AndroidManifest.xml'))
        a=read('mobile/lib/services/auth_api.dart')
        self.assertIn('protected || await CampusTrust.sessionStorageBlocked()',a)
        self.assertIn('await _clearAndroidRestore()',a)
        self.assertIn("'trust/logout-refresh'",a)
    def test_device_settings_rate_and_current_session(self):
        s=fn('backend/cwic/trust052.py','action_reauth')
        self.assertLess(s.index('browser_admit('),s.index('check_password(password)'))
        self.assertIn('email=request.user.email',s)
        self.assertIn('current_key_id',fn('backend/cwic/trust052.py','devices'))
        self.assertIn('id==current) await _invalidateAuthorization()',read('mobile/lib/services/auth_api.dart'))
