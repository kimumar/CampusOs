from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase,override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from .models import TrustedDevice,TrustedSession,DomainEvent,SecurityIncident,TrustAccountState
from .trust052 import start_session
from .device_retirement055h import retire
from .incident_actions055h import contain,remediate
from .trust_primitives052 import device_id,challenge_bytes
from .signing import b64
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

@override_settings(CW_TRUST_ENABLED=True,CW_TRUST_REQUIRED=False,CW_INTEGRITY_REQUIRED=False,CW_ANDROID_HARDWARE_REQUIRED=False,CW_OWNER_MFA_REQUIRED=False)
class TrustLifecycleRuntimeTests(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user(email='trust-h@example.test',password='Synthetic!055h',email_verified=True)
        self.other=get_user_model().objects.create_user(email='trust-other-h@example.test',password='Synthetic!055h',email_verified=True)
        self.private=Ed25519PrivateKey.generate();self.public=b64(self.private.public_key().public_bytes_raw());self.key=device_id(self.public)
    def test_shared_key_retirement_and_no_reenrollment(self):
        start_session(self.user,self.key,self.public);start_session(self.other,self.key,self.public)
        TrustedDevice.objects.filter(user=self.user,key_id=self.key).update(revoked_at=timezone.now())
        self.assertFalse(retire(self.key))
        TrustedDevice.objects.filter(user=self.other,key_id=self.key).update(revoked_at=timezone.now())
        self.assertTrue(retire(self.key));self.assertTrue(retire(self.key))
        with self.assertRaises(ValueError):start_session(self.other,self.key,self.public)
    def test_retirement_requires_single_use_key_proof(self):
        start_session(self.user,self.key,self.public)
        TrustedDevice.objects.filter(user=self.user,key_id=self.key).update(revoked_at=timezone.now())
        client=APIClient();url='/api/v1/auth/trust/'
        challenge=client.post(url+'challenge/',{'public_key':self.public,'purpose':'retire'},format='json')
        self.assertEqual(challenge.status_code,200);nonce=challenge.data['nonce']
        data={'public_key':self.public,'nonce':nonce,'signature':b64(self.private.sign(challenge_bytes('retire',nonce,self.public)))}
        self.assertEqual(client.post(url+'device-retire/',data,format='json').status_code,200)
        self.assertEqual(client.post(url+'device-retire/',data,format='json').status_code,401)
    def test_remediation_bounded_idempotent(self):
        start_session(self.user,self.key,self.public)
        TrustedDevice.objects.filter(user=self.user,key_id=self.key).update(revoked_at=timezone.now())
        incident=SecurityIncident.objects.create(account_id=self.user.pk,day=timezone.now().date(),first_event_id=1,score=8,last_seen=timezone.now())
        self.assertEqual(remediate()['sessions_repaired'],1);self.assertEqual(remediate()['sessions_repaired'],0)
        self.assertEqual(DomainEvent.objects.filter(kind='trust.incident_escalated').count(),1)
        self.assertFalse(TrustedSession.objects.filter(user=self.user,revoked_at__isnull=True).exists())
    def test_owner_containment_once(self):
        start_session(self.user,self.key,self.public)
        incident=SecurityIncident.objects.create(account_id=self.user.pk,day=timezone.now().date(),first_event_id=1,score=8,last_seen=timezone.now())
        version=TrustAccountState.objects.get_or_create(user=self.user)[0].entitlement_version
        with self.assertRaises(ValueError):contain(incident,self.other,'Unauthorized')
        self.other.is_superuser=True;self.other.save(update_fields=['is_superuser'])
        self.assertTrue(contain(incident,self.other,'Synthetic authorized service call'));self.assertFalse(contain(incident,self.other,'Retry'))
        self.assertEqual(TrustAccountState.objects.get(user=self.user).entitlement_version,version+1)
