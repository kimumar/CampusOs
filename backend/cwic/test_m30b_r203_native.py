"""Native-only actual ORM replay/entitlement tests. Never connect to production."""
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.conf import settings
from .account_changes055g import change_account
from django.db import close_old_connections
from django.test import TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone
from .ai_quota_m25b import reserve_core, core_status, QuotaReplay, CoreQuotaExceeded
from .ai_quota_rules_m25b import windows
from .integration052 import TrustIntegrationTests
from .models import TrustedSession
from .trust_primitives052 import token_digest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

class SharedAccountM30B(TransactionTestCase):
    def setUp(self):
        User=get_user_model();self.a=User.objects.create_user(email='r203a@example.test',email_verified=True)
        self.b=User.objects.create_user(email='r203b@example.test',email_verified=True)
        self.now=timezone.now()
    def test_grant_transition_does_not_reset_or_multiply_core(self):
        key=str(uuid.uuid4());reserve_core(self.a,request_id=key,now=self.now)
        User=get_user_model()
        if settings.CW_TRUST_ENABLED:
            with self.assertRaises(ValidationError):
                User.objects.filter(pk=self.a.pk).update(complimentary_lifetime=True)
        change_account(self.a.pk,{'complimentary_lifetime':True})
        self.assertEqual(core_status(self.a,self.now)['used'],1)
        with self.assertRaises(QuotaReplay):reserve_core(self.a,request_id=key,now=self.now,payload={'device':'other'})
        for _ in range(30):reserve_core(self.a,request_id=str(uuid.uuid4()),now=self.now)
        change_account(self.a.pk,{'complimentary_lifetime':False})
        self.assertEqual(core_status(self.a,self.now)['used'],31)
        with self.assertRaises(CoreQuotaExceeded):reserve_core(self.a,request_id=str(uuid.uuid4()),now=self.now)
        self.assertEqual(core_status(self.b,self.now)['used'],0)
        reserve_core(self.b,request_id=key,now=self.now)
        self.assertEqual(core_status(self.b,self.now)['used'],1)
    @skipUnlessDBFeature('has_select_for_update')
    def test_parallel_same_account_same_key_one_charge(self):
        key=str(uuid.uuid4());barrier=Barrier(2);account=self.a.pk
        def attempt(i):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                try:reserve_core(account,request_id=key,now=self.now,payload={'device':i});return 'accepted'
                except QuotaReplay:return 'replay'
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(attempt,(1,2)))
        self.assertEqual(sorted(results),['accepted','replay'])
        self.assertEqual(core_status(account,self.now)['used'],1)

class ProofReplayM30B(TrustIntegrationTests):
    def test_repeated_challenge_is_not_credential_rejection(self):
        key=Ed25519PrivateKey.generate();login=self.login(key);self.assertEqual(login.status_code,200)
        raw=login.data['refresh'];proof=dict(self.proof(key,'refresh',token_digest(raw)),refresh=raw)
        first=self.client.post('/api/v1/auth/trust/refresh/',proof,format='json');self.assertEqual(first.status_code,200)
        retry=self.client.post('/api/v1/auth/trust/refresh/',proof,format='json')
        self.assertEqual(retry.status_code,409);self.assertEqual(retry.data['code'],'refresh_proof_rejected')
        self.assertTrue(TrustedSession.objects.filter(user=self.user,revoked_at__isnull=True).exists())
        replay=dict(self.proof(key,'refresh',token_digest(raw)),refresh=raw)
        denied=self.client.post('/api/v1/auth/trust/refresh/',replay,format='json')
        self.assertEqual(denied.status_code,401);self.assertEqual(denied.data['code'],'refresh_session_rejected')
        self.assertFalse(TrustedSession.objects.filter(user=self.user,revoked_at__isnull=True).exists())
