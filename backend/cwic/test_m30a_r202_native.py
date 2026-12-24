"""Synthetic ORM and API cases; no external key or provider."""
from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from accounts.legal_acceptance_m11_r35 import documents
from accounts.legacy_sessions_r57 import marker
from .models import PolicyDocument, PolicyAcceptance, TrustedDevice, TrustedSession
from .trust052 import certificate, start_session
from .signing import b64, verify
from .trust_primitives052 import device_id
from .account_trust055e import bump_entitlement

@override_settings(CW_TRUST_ENABLED=True,CW_TRUST_REQUIRED=True,CW_TRUST_DISTRIBUTION='store',CW_INTEGRITY_REQUIRED=False,CW_REQUEST_PROOF_REQUIRED=False)
class OfflineAuthorityR202(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user(email='offline-r202@example.test',email_verified=True,complimentary_lifetime=True)
        for key in ("terms", "privacy"):
            PolicyDocument.objects.get_or_create(key=key,version=991,defaults={"title":"Synthetic "+key,"body":"Test-only policy","published_at":timezone.now()-timedelta(days=1)})
        for doc in documents():
            if doc.key in {'terms','privacy'}: PolicyAcceptance.objects.get_or_create(user=self.user,document=doc)
        self.key=Ed25519PrivateKey.generate()
        self.pub=b64(self.key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw))
        self.device=TrustedDevice.objects.create(user=self.user,key_id=device_id(self.pub),public_key=self.pub)
        self.session=TrustedSession.objects.create(user=self.user,device=self.device,password_marker=marker(self.user),refresh_digest='',expires_at=timezone.now()+timedelta(minutes=20))
        self.signer=Ed25519PrivateKey.generate()
        self.patcher=patch('cwic.keyring055e.keyring',return_value=('r202',self.signer));self.patcher.start();self.addCleanup(self.patcher.stop)
    def decoded(self,token,scope='academics'):
        self.assertIsNotNone(token)
        return verify(token,public_keys={'r202':self.signer.public_key()},account=str(self.user.pk),device_key_id=self.device.key_id,now=timezone.now(),minimum_version=1,required_scope=scope)
    def test_lifetime_clipped_to_session(self):
        p=self.decoded(certificate(self.user,self.device,self.session),'premium')
        self.assertLessEqual(p['expires_at'],int(self.session.expires_at.timestamp()))
    def test_stale_user_and_trial_cannot_sign_premium(self):
        from .account_changes055g import change_account
        change_account(self.user.pk,{"complimentary_lifetime":False,"trial_expires_at":timezone.now()+timedelta(hours=72)})
        p=self.decoded(certificate(self.user,self.device,self.session))
        self.assertEqual(p['scope'],['academics'])
        self.assertLessEqual(p['expires_at']-p['issued_at'],86400)
    def test_revoked_device_and_session(self):
        TrustedSession.objects.filter(pk=self.session.pk).update(revoked_at=timezone.now())
        self.assertIsNone(certificate(self.user,self.device,self.session))
        TrustedDevice.objects.filter(pk=self.device.pk).update(revoked_at=timezone.now())
        self.assertIsNone(certificate(self.user,self.device))
    def test_version_floor_and_switch(self):
        before=self.decoded(certificate(self.user,self.device,self.session))['entitlement_version']
        new=Ed25519PrivateKey.generate();pub=b64(new.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw))
        tokens=start_session(self.user,device_id(pub),pub)
        self.assertGreater(tokens['entitlement_version'],before)
        self.session.refresh_from_db();self.assertIsNotNone(self.session.revoked_at)
        self.assertIsNone(certificate(self.user,self.device,self.session))
    def test_endpoint_binding_and_no_store(self):
        api=APIClient();api.force_authenticate(self.user,token={'cw_sid':str(self.session.pk),'cw_device':self.device.key_id})
        r=api.get('/api/v1/auth/trust/entitlement/');self.assertEqual(r.status_code,200)
        self.assertIn('no-store',r['Cache-Control']);self.assertEqual(r.data['offline_projection']['entitlement_version'],r.data['entitlement_version'])
        api.force_authenticate(self.user,token={'cw_sid':str(self.session.pk),'cw_device':'wrong'})
        self.assertEqual(api.get('/api/v1/auth/trust/entitlement/').status_code,403)
    def test_legal_pending_no_signed_grant(self):
        PolicyAcceptance.objects.filter(user=self.user,document__key__in=['terms','privacy']).delete()
        self.assertTrue(any(d.key in {'terms','privacy'} for d in documents()))
        self.assertIsNone(certificate(self.user,self.device,self.session))
