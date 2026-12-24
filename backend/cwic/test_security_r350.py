"""R350 native checks of existing-policy owner gating and proof commit boundaries."""
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch, Mock
from django.contrib.auth import get_user_model
from django.contrib import admin
from django.test import TestCase, RequestFactory, override_settings
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed

from cwic.models import OwnerMFA, RequestReplay, TrustedDevice, TrustedSession
from cwic.owner_mfa055d import mfa


@override_settings(CW_TRUST_ENABLED=False, CW_OWNER_MFA_REQUIRED=False)
class OwnerAdminR350(TestCase):
    def test_only_owner_may_enter_admin_even_with_existing_staff_session(self):
        password='SyntheticOnly!R350Admin7'
        staff=get_user_model().objects.create_user('r350-staff@example.test', password=password, is_staff=True, email_verified=True)
        owner=get_user_model().objects.create_user('r350-owner@example.test', password=password, is_staff=True, is_superuser=True, email_verified=True)
        for user, allowed in ((staff, False), (owner, True)):
            self.assertEqual(admin.site.has_permission(SimpleNamespace(user=user)), allowed)
        self.client.force_login(staff)
        response=self.client.get('/admin/accounts/studentuser/')
        self.assertEqual(response.status_code,302)
        self.assertIn('/admin/login/',response.url)
        self.assertIn('no-store',response['Cache-Control'])
        self.client.logout()
        response=self.client.post('/admin/login/',{'username':staff.email,'password':password,'next':'/admin/'})
        self.assertEqual(response.status_code,200)
        self.assertNotIn('_auth_user_id',self.client.session)
        self.client.force_login(owner)
        self.assertEqual(self.client.get('/admin/').status_code,200)


@override_settings(CW_TRUST_ENABLED=False, CW_OWNER_MFA_REQUIRED=True)
class OwnerMFAR350(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user('r350-mfa@example.test',password='SyntheticOnly!MFA7',is_staff=True,is_superuser=True,email_verified=True)
    def req(self):
        req=RequestFactory().post('/control/security/mfa/',{'action':'start','password':'wrong','bootstrap':'fixture'},REMOTE_ADDR='192.0.2.12')
        req.user=self.user;req.session={};req._dont_enforce_csrf_checks=True
        return req
    def test_unenrolled_password_guesses_share_existing_durable_cap(self):
        # Existing password lane is ten failures/hour. No MFA row is present.
        with patch.object(self.user,'check_password',return_value=False) as verify:
            for _ in range(10):self.assertEqual(mfa(self.req()).status_code,403)
            response=mfa(self.req())
            self.assertEqual(response.status_code,429)
            self.assertGreater(int(response['Retry-After']),0)
            self.assertEqual(verify.call_count,10)
        self.assertFalse(OwnerMFA.objects.filter(user=self.user).exists())
    def test_locked_factor_skips_password_hash(self):
        OwnerMFA.objects.create(user=self.user,encrypted_secret='fixture',locked_until=timezone.now()+timedelta(minutes=5))
        with patch.object(self.user,'check_password',return_value=True) as verify:
            self.assertEqual(mfa(self.req()).status_code,403)
            verify.assert_not_called()


@override_settings(CW_TRUST_ENABLED=False, CW_OWNER_MFA_REQUIRED=False)
class ProofR350(TestCase):
    def test_preloaded_session_cannot_commit_after_revocation(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
        from cwic.signing import b64
        from cwic.trust_primitives052 import request_bytes,device_id
        from accounts.legacy_sessions_r57 import marker
        from cwic.request_proof054 import enforce
        user=get_user_model().objects.create_user('r350-proof@example.test',email_verified=True)
        key=Ed25519PrivateKey.generate();pub=b64(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw))
        device=TrustedDevice.objects.create(user=user,key_id=device_id(pub),public_key=pub)
        session=TrustedSession.objects.create(user=user,device=device,refresh_digest='b'*64,password_marker=marker(user),expires_at=timezone.now()+timedelta(hours=1))
        path='/api/v1/auth/me/';nonce='n'*22;stamp=str(int(timezone.now().timestamp()));token='fixture'
        sig=b64(key.sign(request_bytes('GET',path,token,b'',nonce,stamp)))
        req=SimpleNamespace(_request=RequestFactory().get(path,HTTP_AUTHORIZATION='Bearer '+token,HTTP_X_CW_NONCE=nonce,HTTP_X_CW_TIMESTAMP=stamp,HTTP_X_CW_SIGNATURE=sig))
        req.META=req._request.META
        TrustedDevice.objects.filter(pk=device.pk).update(revoked_at=timezone.now())
        with self.assertRaises(AuthenticationFailed):enforce(req,session)
        self.assertFalse(RequestReplay.objects.filter(session=session,nonce=nonce).exists())
