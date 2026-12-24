"""Native synthetic compatibility-session and shared-network acceptance."""
from datetime import timedelta
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken, AccessToken
from .models import StudentUser, LegacyMobileSession


@override_settings(CW_TRUST_REQUIRED=False, CW_OWNER_MFA_REQUIRED=False,
                   CW_REQUEST_PROOF_REQUIRED=False, CW_INTEGRITY_REQUIRED=False,
                   PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class LegacySessionR57Tests(TestCase):
    password='Synthetic-R57-Only!'
    def setUp(self):
        cache.clear()
        self.user=StudentUser.objects.create_user(email='fixture-r57@example.invalid',password=self.password,email_verified=True)
        self.client=APIClient()
    def tearDown(self):
        cache.clear()
    def login(self,user=None,client=None):
        result=(client or self.client).post('/api/v1/auth/login/',{'email':(user or self.user).email,'password':self.password},format='json')
        self.assertEqual(result.status_code,200,result.data)
        return result.data
    def renew(self,token):
        return self.client.post('/api/v1/auth/refresh/',{'refresh':token},format='json')
    def me(self,token):
        return APIClient().get('/api/v1/auth/me/',HTTP_AUTHORIZATION='Bearer '+token)
    def test_renew_rotation_and_replay_revokes_only_target_session(self):
        a=self.login(); b=self.login()
        refresh=RefreshToken(a['refresh']); self.assertEqual(refresh['exp']-refresh['iat'],30*86400)
        access=AccessToken(a['access']); self.assertEqual(access['exp']-access['iat'],1800)
        row=LegacyMobileSession.objects.get(pk=refresh['cw_legacy_sid']); self.assertNotEqual(row.refresh_digest,a['refresh']);self.assertEqual(len(row.refresh_digest),64)
        rotated=self.renew(a['refresh']);self.assertEqual(rotated.status_code,200,rotated.data)
        self.assertNotEqual(rotated.data['refresh'],a['refresh']);self.assertEqual(self.me(rotated.data['access']).status_code,200)
        self.assertEqual(self.renew(a['refresh']).status_code,401)
        self.assertEqual(self.me(rotated.data['access']).status_code,401)
        self.assertEqual(self.me(b['access']).status_code,200)
    def test_logout_revokes_access_and_refresh_without_access_header(self):
        tokens=self.login();result=self.client.post('/api/v1/auth/logout/',{'refresh':tokens['refresh']},format='json')
        self.assertEqual(result.status_code,200,result.data);self.assertTrue(result.data['revoked'])
        self.assertEqual(self.me(tokens['access']).status_code,401)
        self.assertEqual(self.renew(tokens['refresh']).status_code,401)
    def test_old_untracked_session_requires_password_once(self):
        old=RefreshToken.for_user(self.user)
        self.assertEqual(self.me(str(old.access_token)).status_code,401)
        self.assertEqual(self.renew(str(old)).status_code,401)
        self.assertEqual(self.me(self.login()['access']).status_code,200)
    def test_disable_reenable_and_password_change_do_not_resurrect(self):
        a=self.login();self.user.is_active=False;self.user.save(update_fields=['is_active']);self.user.is_active=True;self.user.save(update_fields=['is_active'])
        self.assertEqual(self.me(a['access']).status_code,401)
        b=self.login();StudentUser.objects.filter(pk=self.user.pk).update(is_active=False);StudentUser.objects.filter(pk=self.user.pk).update(is_active=True)
        self.assertEqual(self.renew(b['refresh']).status_code,401)
        c=self.login();self.user.set_password('Synthetic-New-R57!');self.user.save(update_fields=['password'])
        self.assertEqual(self.renew(c['refresh']).status_code,401)
    def test_expired_session_rejected_even_with_valid_jwt(self):
        a=self.login();LegacyMobileSession.objects.filter(user=self.user).update(expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.me(a['access']).status_code,401)
        self.assertEqual(self.renew(a['refresh']).status_code,401)
    def test_shared_ip_independent_accounts_and_refresh(self):
        # Same peer IP, more than historical 30 requests/hour. Not a production load test.
        for i in range(40):
            u=StudentUser.objects.create_user(email=f'shared-{i}@example.invalid',password=self.password,email_verified=True)
            tokens=self.login(u);self.assertEqual(self.renew(tokens['refresh']).status_code,200)
        for _ in range(10):
            self.assertEqual(self.client.post('/api/v1/auth/login/',{'email':self.user.email,'password':'wrong'},format='json').status_code,401)
        self.assertEqual(self.client.post('/api/v1/auth/login/',{'email':self.user.email,'password':self.password},format='json').status_code,429)
        another=StudentUser.objects.create_user(email='unrelated@example.invalid',password=self.password,email_verified=True)
        self.assertEqual(self.me(self.login(another)['access']).status_code,200)
