"""Runtime definitions for central entitlement, security mutation, replay and incident gates."""
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase,override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from .models import TrustAccountState,TrustedSession,DomainEvent,SecurityIncident
from .account_changes055g import change_account
from .incident055g import scan
from .trust052 import start_session
from .signing import b64
from .trust_primitives052 import device_id,token_digest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

@override_settings(CW_TRUST_ENABLED=True,CW_TRUST_REQUIRED=False,CW_INTEGRITY_REQUIRED=False,CW_ANDROID_HARDWARE_REQUIRED=False,CW_OWNER_MFA_REQUIRED=False)
class TrustCompletionTests(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user(email='trust-completion@example.test',password='SyntheticPassword!055G',email_verified=True)
    def test_sensitive_bulk_writes_rejected_and_change_audited(self):
        q=get_user_model().objects.filter(pk=self.user.pk)
        with self.assertRaises(ValidationError):q.update(paid_until=timezone.now())
        self.user.is_active=False
        with self.assertRaises(ValidationError):get_user_model().objects.bulk_update([self.user],['is_active'])
        self.user.refresh_from_db();self.assertTrue(self.user.is_active)
        q.update(first_name='Allowed')
        initial=TrustAccountState.objects.get_or_create(user=self.user)[0].entitlement_version
        change_account(self.user.pk,{'paid_until':timezone.now()+timedelta(days=1)})
        self.assertEqual(TrustAccountState.objects.get(user=self.user).entitlement_version,initial+1)
    def test_incidents_idempotent_and_owner_only(self):
        for i in range(3):DomainEvent.objects.create(key='trust:test:055g:'+str(i),kind='trust.apple_risk_review',payload={'account':str(self.user.pk),'ignored':'synthetic secret'})
        scan();scan();incident=SecurityIncident.objects.get(account_id=self.user.pk)
        self.assertEqual(incident.score,12);self.assertEqual(incident.signal_count,3)
        self.client.force_login(self.user);self.assertNotEqual(self.client.get('/control/security/incidents/').status_code,200)
    def test_expired_premium_routes_fail_closed(self):
        client=APIClient();client.force_authenticate(self.user)
        change_account(self.user.pk, {'paid_until': timezone.now()-timedelta(days=1)})
        self.user.refresh_from_db()
        self.assertEqual(client.get('/api/v1/auth/community-pulse/week/').status_code,410)
        routes=['/api/v1/gigs/jobs/','/api/v1/gigs/jobs/1/','/api/v1/gigs/ai-platforms/','/api/v1/cwic/circles/','/api/v1/cwic/opportunities/','/api/v1/cwic/opportunities/1/match/','/api/v1/cwic/connect/1/import-preview/','/api/v1/cwic/circles/1/posts/','/api/v1/cwic/circles/1/sessions/','/api/v1/cwic/circles/1/objectives/']
        for route in routes:
            with self.subTest(route=route):self.assertIn(client.get(route).status_code,(403,404))
        # Verified Free users retain their own academic records and WorkLife access.
        from accounts.cloud_models import AcademicRecord
        other=get_user_model().objects.create_user(email='other-trust-records@example.test',email_verified=True)
        for owner, rid in ((self.user,'own'),(other,'other')):
            AcademicRecord.objects.create(user=owner,kind='course',record_id=rid,payload={'id':rid},modified_at=timezone.now())
        records=client.get('/api/v1/auth/academic-records/')
        self.assertEqual(records.status_code,200)
        self.assertEqual([row['id'] for row in records.data['records']],['own'])
        self.assertIn('no-store',records['Cache-Control'])
        self.assertEqual(client.get('/api/v1/cwic/worklife/').status_code,200)
        response=client.get('/api/v1/gigs/jobs/');self.assertIn('no-store',response['Cache-Control'])

    def test_valid_device_proof_with_old_refresh_revokes_session(self):
        from .trust_primitives052 import challenge_bytes
        client=APIClient();key=Ed25519PrivateKey.generate();pub=b64(key.public_key().public_bytes_raw());tokens=start_session(self.user,device_id(pub),pub)
        raw=tokens['refresh'];url='/api/v1/auth/trust/'
        def replay():
            c=client.post(url+'challenge/',{'public_key':pub,'purpose':'refresh'},format='json');self.assertEqual(c.status_code,200);nonce=c.data['nonce']
            return client.post(url+'refresh/',{'refresh':raw,'public_key':pub,'nonce':nonce,'signature':b64(key.sign(challenge_bytes('refresh',nonce,pub,token_digest(raw))))},format='json')
        self.assertEqual(replay().status_code,200);self.assertEqual(replay().status_code,401)
        self.assertFalse(TrustedSession.objects.filter(user=self.user,revoked_at__isnull=True).exists())
        self.assertEqual(DomainEvent.objects.filter(kind='trust.refresh_replay').count(),1)
