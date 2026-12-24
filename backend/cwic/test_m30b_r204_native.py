"""Staged real database and device-proof integration cases; synthetic accounts only."""
from .integration052 import TrustIntegrationTests
from .trust_rotation_r204 import rotation_binding
from .trust_primitives052 import token_digest
from .models import TrustedSession
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

class RotationRecoveryTests(TrustIntegrationTests):
 def rotate(self,key,raw,op):
  data=dict(self.proof(key,'refresh',rotation_binding(token_digest(raw),op)),refresh=raw,rotation_id=op)
  return self.client.post('/api/v1/auth/trust/refresh/',data,format='json')
 def test_lost_response(self):
  k=Ed25519PrivateKey.generate();login=self.login(k);self.assertEqual(login.status_code,200);raw=login.data['refresh'];first=self.rotate(k,raw,'a'*43);self.assertEqual(first.status_code,200)
  retry=self.rotate(k,raw,'a'*43);self.assertEqual(retry.status_code,200);self.assertEqual(first.data['refresh'],retry.data['refresh']);self.assertIsNone(retry.data['offline_certificate']);self.assertEqual(TrustedSession.objects.filter(revoked_at__isnull=True).count(),1)
 def test_unrelated_replay_revokes(self):
  k=Ed25519PrivateKey.generate();raw=self.login(k).data['refresh'];self.assertEqual(self.rotate(k,raw,'a'*43).status_code,200);self.assertEqual(self.rotate(k,raw,'b'*43).status_code,401);self.assertFalse(TrustedSession.objects.filter(revoked_at__isnull=True).exists())
 def test_corrupt_recovery_recoverable(self):
  k=Ed25519PrivateKey.generate();raw=self.login(k).data['refresh'];self.assertEqual(self.rotate(k,raw,'a'*43).status_code,200);TrustedSession.objects.update(rotation_encrypted_refresh='corrupt');self.assertEqual(self.rotate(k,raw,'a'*43).status_code,503);self.assertTrue(TrustedSession.objects.filter(revoked_at__isnull=True).exists())
 def test_other_device_does_not_recover(self):
  k=Ed25519PrivateKey.generate();raw=self.login(k).data['refresh'];self.assertEqual(self.rotate(k,raw,'a'*43).status_code,200);r=self.rotate(Ed25519PrivateKey.generate(),raw,'a'*43);self.assertIn(r.status_code,(401,409));self.assertTrue(TrustedSession.objects.filter(revoked_at__isnull=True).exists())
 def test_old_operation_after_next_rotation(self):
  k=Ed25519PrivateKey.generate();raw=self.login(k).data['refresh'];first=self.rotate(k,raw,'a'*43);self.assertEqual(first.status_code,200);self.assertEqual(self.rotate(k,first.data['refresh'],'b'*43).status_code,200);self.assertEqual(self.rotate(k,raw,'a'*43).status_code,401)

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import TransactionTestCase, override_settings, skipUnlessDBFeature
from rest_framework.test import APIClient

@override_settings(CW_TRUST_REQUIRED=True,CW_TRUST_ENABLED=True)
class ConcurrentRotationRecoveryTests(TransactionTestCase):
 @skipUnlessDBFeature('has_select_for_update')
 def test_two_fresh_proofs_same_operation_one_successor(self):
  self.client=APIClient();self.user=get_user_model().objects.create_user(email='parallel-r204@example.test',password='SyntheticTestOnly!452',email_verified=True,complimentary_lifetime=True)
  key=Ed25519PrivateKey.generate();login=TrustIntegrationTests.login(self,key);self.assertEqual(login.status_code,200);raw=login.data['refresh'];op='z'*43
  proofs=[dict(self.proof(key,'refresh',rotation_binding(token_digest(raw),op)),refresh=raw,rotation_id=op) for _ in range(2)]
  barrier=Barrier(2)
  def attempt(proof):
   close_old_connections()
   try:
    barrier.wait(timeout=10);r=APIClient().post('/api/v1/auth/trust/refresh/',proof,format='json');return r.status_code,r.data.get('refresh')
   finally:close_old_connections()
  with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(attempt,proofs))
  self.assertEqual([x[0] for x in results],[200,200]);self.assertEqual(results[0][1],results[1][1]);self.assertEqual(TrustedSession.objects.get(user=self.user,revoked_at__isnull=True).refresh_digest,token_digest(results[0][1]))
 def proof(self,key,purpose,binding=''):
  return TrustIntegrationTests.proof(self,key,purpose,binding)
