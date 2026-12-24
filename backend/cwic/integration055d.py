"""New integration definitions: run against SQLite AND PostgreSQL in CI."""
from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase,override_settings,Client
from django.utils import timezone
from rest_framework.test import APIClient
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from .signing import b64
from .trust_primitives052 import challenge_bytes,token_digest
from .models import DeviceRecovery,TrustedDevice,TrustedSession,OwnerMFA,TrustIntegrity
from .trust_rules055d import totp
from .owner_mfa055d import verify_factor,code_hash
import os,time,re

@override_settings(CW_TRUST_ENABLED=True,CW_TRUST_REQUIRED=True,CW_INTEGRITY_ENABLED=True,CW_INTEGRITY_REQUIRED=False,CW_REQUEST_PROOF_REQUIRED=False)
class TrustRecoveryTests(TestCase):
    def setUp(self):
        cache.clear();self.password='SyntheticRecovery!055D';self.user=get_user_model().objects.create_user(email='recover055d@example.test',password=self.password,email_verified=True,complimentary_lifetime=True);self.api=APIClient()
    def proof(self,key,purpose,binding=''):
        pub=b64(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw));r=self.api.post('/api/v1/auth/trust/challenge/',{'public_key':pub,'purpose':purpose},format='json');self.assertEqual(r.status_code,200);n=r.data['nonce'];return {'public_key':pub,'nonce':n,'signature':b64(key.sign(challenge_bytes(purpose,n,pub,binding)))}
    def post(self,path,data):return self.api.post('/api/v1/auth/trust/'+path+'/',data,format='json')
    def login(self,key):return self.post('login',dict(self.proof(key,'login'),email=self.user.email,password=self.password))
    def test_recovery_revokes_old_keys_without_resetting_trial(self):
        a,b,c=(Ed25519PrivateKey.generate() for _ in range(3));first=self.login(a);self.assertEqual(first.status_code,200);self.assertEqual(self.login(b).status_code,200)
        with patch('cwic.recovery055d.send_message') as send:
            result=self.post('recovery/start',dict(self.proof(c,'rec_start'),email=self.user.email,password=self.password));self.assertEqual(result.status_code,200);code=re.search(r'code is ([A-Za-z0-9_-]+)\.',send.call_args.args[2]).group(1)
        data=dict(self.proof(c,'rec_finish',token_digest(code)),email=self.user.email,password=self.password,code=code)
        self.assertEqual(self.post('recovery/finish',data).status_code,200);self.assertEqual(self.post('recovery/finish',data).status_code,401)
        self.assertEqual(TrustedDevice.objects.filter(user=self.user,revoked_at__isnull=True).count(),1);self.assertEqual(TrustedSession.objects.filter(user=self.user,revoked_at__isnull=True).count(),1);self.assertFalse(DeviceRecovery.objects.filter(user=self.user).exists());self.user.refresh_from_db();self.assertTrue(self.user.complimentary_lifetime);self.assertIsNone(self.user.trial_started_at)
    def test_bad_recovery_code_counts_and_cannot_revoke(self):
        a,b=(Ed25519PrivateKey.generate() for _ in range(2));self.assertEqual(self.login(a).status_code,200)
        with patch('cwic.recovery055d.send_message'):
            self.assertEqual(self.post('recovery/start',dict(self.proof(b,'rec_start'),email=self.user.email,password=self.password)).status_code,200)
        wrong='bad-code';self.assertEqual(self.post('recovery/finish',dict(self.proof(b,'rec_finish',token_digest(wrong)),email=self.user.email,password=self.password,code=wrong)).status_code,401)
        self.assertEqual(DeviceRecovery.objects.get(user=self.user).attempts,1);self.assertEqual(TrustedDevice.objects.filter(user=self.user,revoked_at__isnull=True).count(),1)
    def test_client_cannot_post_plain_integrity_verdict(self):
        key=Ed25519PrivateKey.generate();r=self.login(key);self.assertEqual(r.status_code,200);self.api.credentials(HTTP_AUTHORIZATION='Bearer '+r.data['access'])
        r=self.post('integrity/challenge',{});self.assertEqual(r.status_code,200)
        self.assertEqual(self.post('integrity/verify',{'nonce':r.data['nonce'],'provider':'play','token':'pretend','verdict':'PLAY_RECOGNIZED'}).status_code,403);self.assertFalse(TrustIntegrity.objects.exists())

class MFAFactorTests(TestCase):
    def test_replay_and_single_use_recovery(self):
        user=get_user_model().objects.create_superuser(email='owner055d@example.test',password='SyntheticOwner!055D');key=Fernet.generate_key();raw=b'01234567890123456789';code='synthetic-recovery'
        with patch.dict(os.environ,{'CW_OWNER_MFA_KEY':key.decode()}):
            row=OwnerMFA.objects.create(user=user,encrypted_secret=Fernet(key).encrypt(raw).decode(),recovery_hashes=[code_hash(user,code)])
            current=totp(raw,int(time.time())//30);self.assertTrue(verify_factor(row,current));self.assertFalse(verify_factor(row,current));self.assertTrue(verify_factor(row,code));self.assertFalse(verify_factor(row,code));self.assertEqual(row.recovery_hashes,[])
    @override_settings(CW_OWNER_MFA_REQUIRED=True)
    def test_middleware_blocks_owner_without_factor(self):
        from django.test import RequestFactory
        from django.http import HttpResponse
        from .owner_mfa055d import OwnerMFAMiddleware
        user=get_user_model().objects.create_superuser(email='mfa-gate055d@example.test',password='SyntheticOwner!055D');request=RequestFactory().get('/control/');request.user=user;request.session={}
        self.assertEqual(OwnerMFAMiddleware(lambda _:HttpResponse('allowed'))(request).status_code,302)
        request=RequestFactory().post('/admin/accounts/studentuser/');request.user=user;request.session={};self.assertEqual(OwnerMFAMiddleware(lambda _:HttpResponse('allowed'))(request).status_code,403)
