"""Native Django acceptance fixtures; cryptographic provider/device acceptance separate."""
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase,override_settings
from django.utils import timezone
from accounts.legacy_sessions_r57 import marker
from .models import TrustedDevice,TrustedSession,AndroidRestoreCredentialR109,TrustChallenge
from .restore_r109 import challenge,use_challenge,revoke_restore,session
from .trust_primitives052 import device_id
from .signing import b64
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from types import SimpleNamespace

@override_settings(CW_TRUST_ENABLED=True,CW_TRUST_REQUIRED=True,CW_REQUEST_PROOF_REQUIRED=True,CW_INTEGRITY_REQUIRED=False,CW_OWNER_MFA_REQUIRED=False)
class RestoreNativeR109(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user(email='restore-r109@example.test',password='SyntheticOnly!109',email_verified=True)
        pub=b64(Ed25519PrivateKey.generate().public_key().public_bytes_raw())
        self.device=TrustedDevice.objects.create(user=self.user,key_id=device_id(pub),public_key=pub)
        self.s=TrustedSession.objects.create(user=self.user,device=self.device,password_marker=marker(self.user),refresh_digest='a'*64,expires_at=timezone.now()+timedelta(days=1))
        self.cred=AndroidRestoreCredentialR109.objects.create(user=self.user,device=self.device,source_session=self.s,credential_id='c3ludGhldGlj',public_key=b'fixture-not-a-real-key',account_marker=marker(self.user),expires_at=self.s.expires_at)
    def test_nonce_consumed_once(self):
        nonce=challenge(self.device.key_id,'restore_make')
        self.assertEqual(len(use_challenge(nonce,self.device.key_id,'restore_make')),32)
        with self.assertRaises(ValueError):use_challenge(nonce,self.device.key_id,'restore_make')
    def test_challenge_wrong_key_and_expiry(self):
        nonce=challenge(self.device.key_id,'restore_make')
        with self.assertRaises(ValueError):use_challenge(nonce,'b'*64,'restore_make')
        TrustChallenge.objects.filter(nonce=nonce).update(expires_at=timezone.now()-timedelta(seconds=1))
        with self.assertRaises(ValueError):use_challenge(nonce,self.device.key_id,'restore_make')
    def test_email_change_revokes_session_and_restore(self):
        self.user.email='changed-r109@example.test';self.user.save(update_fields=['email'])
        self.s.refresh_from_db();self.cred.refresh_from_db()
        self.assertIsNotNone(self.s.revoked_at);self.assertIsNotNone(self.cred.revoked_at)
    def test_scope_and_revocation(self):
        other=get_user_model().objects.create_user(email='other-r109@example.test',password='SyntheticOnly!109',email_verified=True)
        with self.assertRaises(ValueError):session(SimpleNamespace(user=other,auth={'cw_sid':str(self.s.pk)}))
        revoke_restore(other);self.cred.refresh_from_db();self.assertIsNone(self.cred.revoked_at)
        revoke_restore(self.user,self.device);self.cred.refresh_from_db();self.assertIsNotNone(self.cred.revoked_at)
