"""Native R56 authentication regression; no real payments or live data."""
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework.request import Request
from rest_framework_simplejwt.tokens import AccessToken
from .models import StudentUser
from .auth_throttles import ChallengeThrottle, LoginIPThrottle, RefreshCredentialThrottle

@override_settings(CW_TRUST_REQUIRED=False, CW_OWNER_MFA_REQUIRED=False)
class GroupAAuthenticationR56(TestCase):
    def setUp(self):
        cache.clear()
        self.email = 'r56-fixture@example.invalid'
        self.password = 'Synthetic-R56-Only!'
        self.user = StudentUser.objects.create_user(email=self.email, password=self.password, email_verified=True)
        self.client = APIClient()
    def tearDown(self):
        cache.clear()
    def test_successful_password_checks_do_not_consume_failure_quota(self):
        for _ in range(12):
            result = self.client.post('/api/v1/auth/login/', {'email': self.email, 'password': self.password}, format='json')
            self.assertEqual(result.status_code, 200, result.data)
        token = AccessToken(result.data['access'])
        self.assertEqual(token['exp'] - token['iat'], 1800)
    def test_failed_password_checks_are_bounded(self):
        for _ in range(10):
            result = self.client.post('/api/v1/auth/login/', {'email': self.email, 'password': 'incorrect'}, format='json')
            self.assertEqual(result.status_code, 401)
        self.assertEqual(self.client.post('/api/v1/auth/login/', {'email': self.email, 'password': self.password}, format='json').status_code, 429)
    def test_separate_lanes_and_no_forwarded_address_spoofing(self):
        factory = APIRequestFactory()
        def req(purpose):
            r = factory.post('/', {'purpose': purpose, 'refresh': 'fixture-secret'}, format='json', REMOTE_ADDR='192.0.2.9', HTTP_X_FORWARDED_FOR='203.0.113.1')
            from rest_framework.parsers import JSONParser
            return Request(r, parsers=[JSONParser()])
        a, b = req('login'), req('refresh')
        self.assertNotEqual(ChallengeThrottle().get_cache_key(a, None), ChallengeThrottle().get_cache_key(b, None))
        self.assertEqual(LoginIPThrottle().get_ident(a), '192.0.2.9')
        self.assertNotIn('fixture-secret', RefreshCredentialThrottle().get_cache_key(a, None))
