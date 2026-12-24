"""R351 credential-identity, malformed input and password-reset regression tests."""
from types import SimpleNamespace
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.tokens import RefreshToken
from .authentication056 import VerifiedJWTAuthentication
from .auth_throttles import RefreshIPThrottle, RefreshCredentialThrottle
from .legacy_sessions_r57 import start, rotate


@override_settings(CW_TRUST_REQUIRED=False, CW_OWNER_MFA_REQUIRED=False, CW_REQUEST_PROOF_REQUIRED=False, CW_INTEGRITY_REQUIRED=False)
class AuthenticationR351(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(email='r351-session@example.test', password='SyntheticOnly!351', email_verified=True)

    def test_issued_and_rotated_sessions_carry_authoritative_identity(self):
        client = APIClient()
        response = client.post('/api/v1/auth/login/', {'email':self.user.email, 'password':'SyntheticOnly!351'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['account_id'], str(self.user.pk))
        response = client.post('/api/v1/auth/refresh/', {'refresh':response.data['refresh']}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['account_id'], str(self.user.pk))

    def test_password_change_invalidates_token_and_bound_refresh(self):
        pair = start(self.user)
        token = RefreshToken(pair['refresh']).access_token
        self.user.set_password('NewSyntheticOnly!351')
        self.user.save(update_fields=['password'])
        with self.assertRaises(AuthenticationFailed):
            VerifiedJWTAuthentication().get_user(token)
        with self.assertRaises(AuthenticationFailed):
            rotate(pair['refresh'])

    def test_malformed_logout_body_is_controlled_rejection(self):
        response = APIClient().post('/api/v1/auth/logout/', ['refresh'], format='json')
        self.assertIn(response.status_code, (401,403))

    def test_invalid_unicode_credential_has_no_hash_but_still_ip_lane(self):
        request = SimpleNamespace(data={'refresh':'\ud800'}, META={'REMOTE_ADDR':'192.0.2.3'})
        self.assertIsNone(RefreshCredentialThrottle().get_cache_key(request,None))
        self.assertIn('192.0.2.3',RefreshIPThrottle().get_cache_key(request,None))
