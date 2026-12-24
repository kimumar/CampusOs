from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase,override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from .signing import b64
from .trust_primitives052 import challenge_bytes,token_digest
from .models import TrustedDevice,TrustedSession,OperationRun
from .autopilot052 import tick
from unittest.mock import patch

@override_settings(CW_TRUST_REQUIRED=True,CW_TRUST_ENABLED=True)
class TrustIntegrationTests(TestCase):
 def setUp(self):
    self.client=APIClient();self.user=get_user_model().objects.create_user(email='device@example.test',password='SyntheticTestOnly!452',email_verified=True,complimentary_lifetime=True)
 def proof(self,key,purpose,binding=''):
    pub=b64(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw));r=self.client.post('/api/v1/auth/trust/challenge/',{'public_key':pub,'purpose':purpose},format='json');self.assertEqual(r.status_code,200);n=r.data['nonce'];return {'public_key':pub,'nonce':n,'signature':b64(key.sign(challenge_bytes(purpose,n,pub,binding)))}
 def login(self,key):
    return self.client.post('/api/v1/auth/trust/login/',dict(self.proof(key,'login'),email=self.user.email,password='SyntheticTestOnly!452'),format='json')
 def test_revocation_and_limit(self):
    a,b,c=(Ed25519PrivateKey.generate() for _ in range(3));first=self.login(a);self.assertEqual(first.status_code,200);second=self.login(b);self.assertEqual(second.status_code,200);self.assertEqual(self.login(c).status_code,401);self.assertEqual(TrustedDevice.objects.count(),2);self.assertEqual(TrustedSession.objects.filter(revoked_at__isnull=True).count(),1);self.client.credentials(HTTP_AUTHORIZATION='Bearer '+first.data['access']);self.assertEqual(self.client.get('/api/v1/auth/me/').status_code,401)
 def test_refresh_rotation(self):
    k=Ed25519PrivateKey.generate();r=self.login(k);self.assertEqual(r.status_code,200);raw=r.data['refresh'];p=dict(self.proof(k,'refresh',token_digest(raw)),refresh=raw);self.assertEqual(self.client.post('/api/v1/auth/trust/refresh/',p,format='json').status_code,200);self.assertEqual(self.client.post('/api/v1/auth/trust/refresh/',p,format='json').status_code,409);self.assertEqual(self.client.post('/api/v1/auth/refresh/',{'refresh':raw},format='json').status_code,401)

class OperationsTests(TestCase):
 def test_due_lease(self):
    with patch('cwic.autopilot052.tasks',return_value={'operational_event_aggregation':(3600,lambda:{'done':1})}):
     self.assertEqual(tick(),{'operational_event_aggregation':'ok'});self.assertEqual(tick(),{});self.assertEqual(OperationRun.objects.get(task='operational_event_aggregation').summary,{'done':1})
 def test_failure(self):
    def fail():raise ValueError('secret details')
    with patch('cwic.autopilot052.tasks',return_value={'test':(3600,fail)}):
     self.assertEqual(tick(),{'test':'review_required'});self.assertEqual(tick(),{'test':'review_required'});self.assertEqual(OperationRun.objects.get(task='test').last_error,'recovery_review_required')
