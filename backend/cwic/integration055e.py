"""Runtime regression definitions; requires Django/DRF and migrated test DB."""
from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase,override_settings
from django.utils import timezone
from django.db import transaction
from rest_framework.test import APIClient
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .models import OwnerMFABootstrap,TrialIdentity,TrustAccountState,ExternalIdentity,DeviceRecovery,TrustedSession
from .owner_mfa055d import bootstrap_hash,use_bootstrap
from .signing import b64
from .account_trust055e import bump_entitlement
from .trust_primitives052 import challenge_bytes,token_digest
from .trial_identity055e import claim_trial

class TrustStateTests(TestCase):
    @override_settings(CW_TRUST_ENABLED=True,CW_TRUST_DISTRIBUTION='store',CW_INTEGRITY_REQUIRED=False)
    def test_r195_signed_premium_scope_is_not_in_trial_certificate(self):
        from .models import TrustedDevice
        from .trust052 import certificate
        from .signing import verify
        user=get_user_model().objects.create_user(email='r195-cert@example.test',email_verified=True,trial_expires_at=timezone.now()+timedelta(days=1))
        from accounts.legal_acceptance_m11_r35 import documents
        from .models import PolicyAcceptance
        for doc in documents():
            if doc.key in {'terms','privacy'}:PolicyAcceptance.objects.get_or_create(user=user,document=doc)
        device=TrustedDevice.objects.create(user=user,key_id='r195-device',public_key='synthetic')
        key=Ed25519PrivateKey.generate()
        with patch('cwic.keyring055e.keyring',return_value=('r195-key',key)):
            trial=certificate(user,device)
            args=dict(public_keys={'r195-key':key.public_key()},account=str(user.pk),device_key_id=device.key_id,now=timezone.now(),minimum_version=1)
            self.assertIsNotNone(trial)
            self.assertIn('academics',verify(trial,required_scope='academics',**args)['scope'])
            with self.assertRaises(ValueError):verify(trial,required_scope='premium',**args)
            user.complimentary_lifetime=True;user.save(update_fields=['complimentary_lifetime'])
            premium=certificate(user,device)
            args['now']=timezone.now()
            self.assertIn('premium',verify(premium,required_scope='premium',**args)['scope'])

    def test_owner_bootstrap_is_bound_expiring_and_single_use(self):
        user=get_user_model().objects.create_superuser(email='owner-bootstrap@example.test',password='SyntheticPassword!055E');code='synthetic-bootstrap';now=timezone.now()
        row=OwnerMFABootstrap.objects.create(user=user,digest=bootstrap_hash(user,code),expires_at=now+timedelta(minutes=15))
        self.assertFalse(use_bootstrap(user,'wrong'));row.refresh_from_db();self.assertEqual(row.attempts,1)
        self.assertTrue(use_bootstrap(user,code));self.assertFalse(use_bootstrap(user,code))
    def test_owner_bootstrap_attempt_ceiling(self):
        user=get_user_model().objects.create_superuser(email='owner-limit@example.test',password='SyntheticPassword!055E');code='synthetic-bootstrap';OwnerMFABootstrap.objects.create(user=user,digest=bootstrap_hash(user,code),expires_at=timezone.now()+timedelta(minutes=15))
        for _ in range(5):self.assertFalse(use_bootstrap(user,'wrong'))
        self.assertFalse(use_bootstrap(user,code))
    def test_entitlement_version_increments_without_changing_access(self):
        user=get_user_model().objects.create_user(email='version@example.test',password='SyntheticPassword!055E',email_verified=True,complimentary_lifetime=True)
        with transaction.atomic():
            user=get_user_model().objects.select_for_update().get(pk=user.pk);bump_entitlement(user);bump_entitlement(user)
        self.assertEqual(TrustAccountState.objects.get(user=user).entitlement_version,3);self.assertTrue(user.complimentary_lifetime)
    @override_settings(CW_TRIAL_IDENTITY_ENABLED=True)
    def test_trial_ledger_survives_account_recreation(self):
        with patch.dict('os.environ',{'CW_TRIAL_IDENTITY_KEY':b64(b'k'*32)}):
            user=get_user_model().objects.create_user(email='recreated@example.test',password='SyntheticPassword!055E',email_verified=True)
            self.assertTrue(claim_trial(user));self.assertTrue(claim_trial(user));user.delete()
            other=get_user_model().objects.create_user(email='recreated@example.test',password='SyntheticPassword!055E',email_verified=True)
            self.assertFalse(claim_trial(other));self.assertEqual(TrialIdentity.objects.count(),1)
    @override_settings(CW_TRIAL_IDENTITY_ENABLED=True)
    def test_lifetime_never_consumes_new_trial(self):
        from accounts.trial_activation055e import activate_verified
        with patch.dict('os.environ',{'CW_TRIAL_IDENTITY_KEY':b64(b'k'*32)}):
            user=get_user_model().objects.create_user(email='complimentary@example.test',password='SyntheticPassword!055E',complimentary_lifetime=True)
            user=activate_verified(user);self.assertTrue(user.email_verified);self.assertIsNone(user.trial_started_at);self.assertFalse(TrialIdentity.objects.exists())

@override_settings(CW_TRUST_ENABLED=True,CW_TRUST_REQUIRED=True,CW_INTEGRITY_REQUIRED=False,CW_REQUEST_PROOF_REQUIRED=False)
class ProviderRecoveryTests(TestCase):
    def test_provider_only_account_recovery_requires_fresh_linked_proof(self):
        cache.clear();user=get_user_model().objects.create_user(email='provider-only@example.test',password=None,email_verified=True,complimentary_lifetime=True)
        ExternalIdentity.objects.create(user=user,provider='google',subject='known-provider-subject')
        api=APIClient();key=Ed25519PrivateKey.generate();public=b64(key.public_key().public_bytes_raw());url='/api/v1/auth/trust/'
        def data(purpose,token,code=None):
            r=api.post(url+'challenge/',{'public_key':public,'purpose':purpose},format='json');self.assertEqual(r.status_code,200);nonce=r.data['nonce'];binding=(token_digest(code) if code else '')+token_digest(token)
            return {'public_key':public,'nonce':nonce,'signature':b64(key.sign(challenge_bytes(purpose,nonce,public,binding))),'provider':'google','identity_token':token,**({'code':code} if code else {})}
        with patch('cwic.oidc052.verify_identity',return_value={'sub':'unknown'}):
            self.assertEqual(api.post(url+'recovery/start/',data('rec_start','first'),format='json').status_code,401)
        with patch('cwic.oidc052.verify_identity',return_value={'sub':'known-provider-subject'}),patch('cwic.recovery055d.send_message') as mail:
            self.assertEqual(api.post(url+'recovery/start/',data('rec_start','second'),format='json').status_code,200)
            import re
            code=re.search(r'code is ([A-Za-z0-9_-]+)\.',mail.call_args.args[2]).group(1)
            self.assertEqual(api.post(url+'recovery/finish/',data('rec_finish','third',code),format='json').status_code,200)
            self.assertFalse(DeviceRecovery.objects.filter(user=user).exists());self.assertEqual(TrustedSession.objects.filter(user=user,revoked_at__isnull=True).count(),1)
