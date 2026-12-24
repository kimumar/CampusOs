from django.test import TestCase,override_settings
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from .authentication056 import VerifiedJWTAuthentication
from .refresh056 import VerifiedRefreshSerializer
from rest_framework.exceptions import AuthenticationFailed

@override_settings(CW_TRUST_REQUIRED=False,CW_OWNER_MFA_REQUIRED=False,CW_REQUEST_PROOF_REQUIRED=False,CW_INTEGRITY_REQUIRED=False)
class VerifiedAuthentication056(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user(email='verified056@example.test',password='SyntheticOnly!056',email_verified=True)
        from .legacy_sessions_r57 import start
        self.refresh=RefreshToken(start(self.user)['refresh'])
    @override_settings(CW_TRUST_REQUIRED=False,CW_OWNER_MFA_REQUIRED=False)
    def test_verified_legacy_tokens(self):
        self.assertEqual(VerifiedJWTAuthentication().get_user(self.refresh.access_token).pk,self.user.pk)
        self.assertIn('access',VerifiedRefreshSerializer().validate({'refresh':str(self.refresh)}))
        self.user.email_verified=False;self.user.save(update_fields=['email_verified'])
        with self.assertRaises(AuthenticationFailed):VerifiedJWTAuthentication().get_user(self.refresh.access_token)
        with self.assertRaises(AuthenticationFailed):VerifiedRefreshSerializer().validate({'refresh':str(self.refresh)})
    @override_settings(CW_TRUST_REQUIRED=False)
    def test_trusted_token_not_legacy(self):
        self.refresh['cw_sid']='synthetic';self.refresh['cw_device']='synthetic'
        with self.assertRaises(AuthenticationFailed):VerifiedJWTAuthentication().get_user(self.refresh.access_token)
        with self.assertRaises(AuthenticationFailed):VerifiedRefreshSerializer().validate({'refresh':str(self.refresh)})

    @override_settings(CW_TRUST_REQUIRED=False,CW_OWNER_MFA_REQUIRED=False)
    def test_password_change_revokes_tokens(self):
        self.user.set_password('NewSynthetic!056');self.user.save(update_fields=['password'])
        with self.assertRaises(AuthenticationFailed):VerifiedJWTAuthentication().get_user(self.refresh.access_token)
        with self.assertRaises(AuthenticationFailed):VerifiedRefreshSerializer().validate({'refresh':str(self.refresh)})

    @override_settings(CW_TRUST_REQUIRED=False,CW_OWNER_MFA_REQUIRED=False)
    def test_expired_bearer_does_not_block_password_login(self):
        client=APIClient();client.credentials(HTTP_AUTHORIZATION='Bearer invalid')
        response=client.post('/api/v1/auth/login/',{'email':self.user.email,'password':'SyntheticOnly!056'},format='json')
        self.assertEqual(response.status_code,200)
