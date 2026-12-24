"""Runtime test definitions: intentionally not certified without Django/DRF."""
from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase,override_settings
from django.utils import timezone
from django.core.cache import cache
from rest_framework.test import APIClient
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .models import TrustAccountState,TrustedSession,BrowserIdentityFlow,DomainEvent
from .trust052 import start_session
from .signing import b64
from .trust_primitives052 import device_id,token_digest
from .browser_oidc_rules055f import proof_message

@override_settings(CW_TRUST_ENABLED=True,CW_INTEGRITY_REQUIRED=False,CW_ANDROID_HARDWARE_REQUIRED=False)
class TrustLifecycleTests(TestCase):
    def test_entitlement_change_and_password_revocation(self):
        user=get_user_model().objects.create_user(email='lifecycle@example.test',password='SyntheticPassword!055F',email_verified=True)
        key=Ed25519PrivateKey.generate();public=b64(key.public_key().public_bytes_raw());start_session(user,device_id(public),public)
        initial=TrustAccountState.objects.get_or_create(user=user)[0].entitlement_version
        user.paid_until=timezone.now()+timedelta(days=30);user.save(update_fields=['paid_until'])
        self.assertEqual(TrustAccountState.objects.get(user=user).entitlement_version,initial+1)
        self.assertEqual(TrustedSession.objects.filter(user=user,revoked_at__isnull=True).count(),1)
        user.first_name='Example';user.save(update_fields=['first_name']);self.assertEqual(TrustAccountState.objects.get(user=user).entitlement_version,initial+1)
        user.set_password('DifferentSyntheticPassword!055F');user.save(update_fields=['password'])
        self.assertEqual(TrustAccountState.objects.get(user=user).entitlement_version,initial+2)
        self.assertFalse(TrustedSession.objects.filter(user=user,revoked_at__isnull=True).exists())
        self.assertEqual(DomainEvent.objects.filter(kind='trust.account_security_changed',payload__account=str(user.pk)).count(),2)
    def test_browser_handoff_one_time_and_secret_bound(self):
        cache.clear();api=APIClient();key=Ed25519PrivateKey.generate();public=b64(key.public_key().public_bytes_raw());url='/api/v1/auth/trust/'
        cfg={'CW_BROWSER_OIDC':'1','CW_BROWSER_GOOGLE_CLIENT_ID':'client','CW_GOOGLE_CLIENT_IDS':'client','CW_BROWSER_ORIGIN':'https://example.test','CW_BROWSER_OIDC_KEY':Fernet.generate_key().decode()}
        with patch.dict('os.environ',cfg):
            c=api.post(url+'challenge/',{'public_key':public,'purpose':'oauth'},format='json');self.assertEqual(c.status_code,200);nonce=c.data['nonce'];secret='s'*43
            def signed(action,secret):return {'provider':'google','nonce':nonce,'public_key':public,'poll_secret':secret,'signature':b64(key.sign(proof_message(action,'google',nonce,public,token_digest(secret))))}
            self.assertEqual(api.post(url+'browser/start/',signed('start',secret),format='json').status_code,200)
            self.assertEqual(api.post(url+'browser/poll/',signed('poll',secret),format='json').data['status'],'pending')
            state=BrowserIdentityFlow.objects.get(nonce=nonce).state
            with patch('cwic.browser_oidc055f.exchange',return_value='synthetic-id-token'):
                self.assertEqual(api.get(url+'browser/google/callback/',{'state':state,'code':'synthetic-code'}).status_code,200)
            self.assertEqual(api.post(url+'browser/poll/',signed('poll','x'*43),format='json').status_code,400)
            self.assertEqual(api.post(url+'browser/poll/',signed('poll',secret),format='json').data['identity_token'],'synthetic-id-token')
            self.assertEqual(api.post(url+'browser/poll/',signed('poll',secret),format='json').status_code,400)
    @override_settings(CW_TRIAL_IDENTITY_ENABLED=True)
    def test_trial_appeal_without_reused_identity_is_denied(self):
        from .trust_review055f import appeal
        from rest_framework.test import APIRequestFactory,force_authenticate
        user=get_user_model().objects.create_user(email='no-appeal@example.test',password='SyntheticPassword!055F',email_verified=True)
        request=APIRequestFactory().post('/appeal/',{'detail':'Synthetic request'},format='json');force_authenticate(request,user=user)
        self.assertEqual(appeal(request).status_code,409)
