"""M1 isolated ORM, API and web tests. Requires the real Django environment."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, override_settings, Client
from django.utils import timezone
from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes
from rest_framework.test import APIClient
from .models import StudentUser, EmailVerificationCode
from .verification import issue, activate_code, activate_link
from .tokens import email_verification_token

@override_settings(DEBUG=True, CW_TRUST_REQUIRED=False, CW_OWNER_MFA_REQUIRED=False, CW_TRIAL_IDENTITY_ENABLED=False)
class M1Native(TestCase):
    def setUp(self):
        self.api=APIClient();self.password='TestOnlyStrong#7261'
        self.user=StudentUser.objects.create_user(email='m1-fixture@example.invalid',password=self.password)
    def test_activation_rollback_retains_code(self):
        code=issue(self.user)
        with patch('accounts.trial_activation055e.activate_verified',side_effect=RuntimeError('synthetic failure')):
            with self.assertRaises(RuntimeError):activate_code(self.user,code)
        self.assertTrue(EmailVerificationCode.objects.filter(user=self.user).exists())
        self.user.refresh_from_db();self.assertFalse(self.user.email_verified)
        self.assertIsNotNone(activate_code(self.user,code));self.assertIsNone(activate_code(self.user,code))
    def test_expiry_and_five_wrong_codes(self):
        code=issue(self.user);wrong='111111' if code!='111111' else '222222'
        for _ in range(5):self.assertIsNone(activate_code(self.user,wrong))
        self.assertIsNone(activate_code(self.user,code));self.assertEqual(EmailVerificationCode.objects.get(user=self.user).attempts,5)
        EmailVerificationCode.objects.filter(user=self.user).update(sent_at=timezone.now()-timedelta(minutes=2))
        code=issue(self.user);EmailVerificationCode.objects.filter(user=self.user).update(expires_at=timezone.now()-timedelta(seconds=1))
        self.assertIsNone(activate_code(self.user,code))
    def test_code_not_valid_after_email_changes(self):
        code=issue(self.user);self.user.email='other-fixture@example.invalid';self.user.save(update_fields=['email'])
        self.assertIsNone(activate_code(self.user,code))
    def test_link_consumes_pending_code(self):
        code=issue(self.user);token=email_verification_token.make_token(self.user)
        self.assertIsNotNone(activate_link(self.user,token));self.assertIsNone(activate_link(self.user,token));self.assertIsNone(activate_code(self.user,code))
        self.assertFalse(EmailVerificationCode.objects.filter(user=self.user).exists())
    def test_pending_login_routes_to_verification(self):
        payload={'email':self.user.email,'password':self.password}
        self.assertEqual(self.api.post('/api/v1/auth/login/',payload).data['code'],'email_verification_required')
        self.assertRedirects(self.client.post('/join/login/',payload),'/join/verify/',fetch_redirect_response=False)
        self.assertNotIn('_auth_user_id',self.client.session)
    def test_browser_and_api_share_account_password_limit(self):
        payload={'email':self.user.email,'password':'incorrect'}
        for _ in range(5):self.assertEqual(self.api.post('/api/v1/auth/login/',payload).status_code,401)
        for _ in range(5):self.assertEqual(self.client.post('/join/login/',payload).status_code,200)
        self.assertEqual(self.api.post('/api/v1/auth/login/',{'email':self.user.email,'password':self.password}).status_code,429)
    def test_reset_delivery_failure_is_not_existence_oracle(self):
        with patch('accounts.views.send_message',side_effect=RuntimeError('unavailable')):
            a=self.api.post('/api/v1/auth/password-reset/',{'email':self.user.email})
            b=self.api.post('/api/v1/auth/password-reset/',{'email':'absent@example.invalid'})
        self.assertEqual(a.status_code,200);self.assertEqual(a.data,b.data)
    @patch('accounts.views.send_message')
    def test_browser_reset_sends_link(self,mail):
        self.assertContains(self.client.get('/join/forgot-password/'),'Send reset link')
        self.assertEqual(self.client.post('/join/forgot-password/',{'email':self.user.email}).status_code,200)
        self.assertIn('/reset-password/',mail.call_args.args[2])
    def test_reset_form_requires_csrf(self):
        client=Client(enforce_csrf_checks=True)
        uid=urlsafe_base64_encode(force_bytes(self.user.pk));token=default_token_generator.make_token(self.user)
        self.assertEqual(client.post('/reset-password/',{'uid':uid,'token':token,'password':'NewTest#1234567','confirm':'NewTest#1234567'}).status_code,403)
    def test_malformed_json_array_rejected(self):
        self.assertEqual(self.api.post('/api/v1/auth/login/',['invalid'],format='json').status_code,400)
        self.assertEqual(self.api.post('/api/v1/auth/verify-code/',['invalid'],format='json').status_code,400)
    def test_reset_rejects_old_password_without_consuming_token(self):
        uid=urlsafe_base64_encode(force_bytes(self.user.pk));token=default_token_generator.make_token(self.user)
        self.assertEqual(self.api.post('/api/v1/auth/password-reset/confirm/',{'uid':uid,'token':token,'password':self.password}).status_code,400)
        self.assertEqual(self.api.post('/api/v1/auth/password-reset/confirm/',{'uid':uid,'token':token,'password':'AnotherStrong#2864'}).status_code,200)
        self.assertEqual(self.api.post('/api/v1/auth/password-reset/confirm/',{'uid':uid,'token':token,'password':'ThirdStrong#2864'}).status_code,400)
    def test_registration_email_failure_can_resume(self):
        from .legal_acceptance_m11_r35 import registration_documents
        proof={str(d['id']):d['document_sha256'] for d in registration_documents()}
        payload={'email':'new-fixture@example.invalid','password':'SecureSample#72641','legal_acknowledgements':proof}
        with patch('accounts.views.send_code',side_effect=RuntimeError('synthetic unavailable')):
            result=self.api.post('/api/v1/auth/register/',payload,format='json')
        self.assertEqual(result.status_code,503);self.assertEqual(result.data['code'],'verification_delivery_failed')
        account=StudentUser.objects.get(email=payload['email']);self.assertFalse(account.email_verified)
        self.assertEqual(self.api.post('/api/v1/auth/login/',payload,format='json').data['code'],'email_verification_required')
        EmailVerificationCode.objects.filter(user=account).update(sent_at=timezone.now()-timedelta(minutes=2))
        with patch('accounts.views.send_code') as sender:
            self.assertEqual(self.api.post('/api/v1/auth/resend-verification/',{'email':account.email}).status_code,200)
        self.assertEqual(self.api.post('/api/v1/auth/verify-code/',{'email':account.email,'code':sender.call_args.args[1]}).status_code,200)
        self.assertEqual(self.api.post('/api/v1/auth/login/',payload,format='json').status_code,200)
        self.assertEqual(StudentUser.objects.filter(email=account.email).count(),1)
    def test_social_registration_requires_current_consent_and_open_registration(self):
        from rest_framework.test import APIRequestFactory
        from cwic.trust052 import oauth
        from cwic.models import PolicyAcceptance
        from .remote_m11_r12 import publish_legal
        from .legal_acceptance_m11_r35 import registration_documents
        from .business_m09 import current
        owner=StudentUser.objects.create_superuser('owner-m1@example.invalid','SecureOwner#73021')
        publish_legal(owner,'terms','Terms','Synthetic registration terms',0)
        proof={str(d['id']):d['document_sha256'] for d in registration_documents()}
        _,policy=current()
        factory=APIRequestFactory();data={'provider':'google','identity_token':'synthetic','nonce':'synthetic','register':True}
        claims={'sub':'m1-test-subject','email':'social-m1@example.invalid','email_verified':True}
        def call(extra):return oauth(factory.post('/trust/oauth/',{**data,**extra},format='json'))
        with patch('cwic.trust052.enabled',return_value=True),patch('cwic.trust052.consume',return_value=('key','public')),patch('cwic.oidc052.verify_identity',return_value=claims),patch('cwic.trust052.start_session',return_value={'access':'synthetic','refresh':'synthetic'}):
            with patch('accounts.business_m09.current',return_value=(None,{**policy,'registration_enabled':False})):
                self.assertEqual(call({'legal_acknowledgements':proof}).status_code,503)
            self.assertEqual(call({}).status_code,409)
            self.assertFalse(StudentUser.objects.filter(email=claims['email']).exists())
            self.assertEqual(call({'legal_acknowledgements':proof}).status_code,201)
            account=StudentUser.objects.get(email=claims['email']);self.assertTrue(account.email_verified)
            self.assertEqual(set(PolicyAcceptance.objects.filter(user=account).values_list('document_id',flat=True)),{int(k) for k in proof})

    def test_reset_link_admission_precedes_account_lookup(self):
        for method in (self.client.get,self.client.post):
            with patch('accounts.auth_throttles.browser_admit',return_value=(None,30)),patch('accounts.views._get_user') as lookup:
                result=method('/reset-password/',{'uid':'x','token':'x'})
                self.assertEqual(result.status_code,429);lookup.assert_not_called()
                self.assertEqual(result['Retry-After'],'30')
                self.assertIn('no-store',result['Cache-Control'])

    def test_web_registration_delivery_failure_has_correct_verification_action(self):
        from .legal_acceptance_m11_r35 import registration_documents
        data={'email':'web-r107@example.invalid','password':'WebOnly#72641',**{'legal_'+str(d['id']):d['document_sha256'] for d in registration_documents()}}
        with patch('accounts.web_portal.send_code',side_effect=RuntimeError('synthetic unavailable')):
            result=self.client.post('/join/',data)
        self.assertContains(result,'action="/join/verify/"')
        account=StudentUser.objects.get(email=data['email'])
        self.assertFalse(account.email_verified)
        EmailVerificationCode.objects.filter(user=account).update(sent_at=timezone.now()-timedelta(minutes=2))
        with patch('accounts.web_portal.send_code') as sender:
            result=self.client.post('/join/verify/resend/')
        self.assertContains(result,'action="/join/verify/"')
        self.assertRedirects(self.client.post('/join/verify/',{'code':sender.call_args.args[1]}),'/join/login/',fetch_redirect_response=False)
        account.refresh_from_db();self.assertTrue(account.email_verified)

    def test_social_registration_uses_shared_registration_lane(self):
        from rest_framework.test import APIRequestFactory
        from cwic.trust052 import oauth
        factory=APIRequestFactory()
        data={'provider':'google','identity_token':'synthetic','nonce':'synthetic','register':True}
        claims={'sub':'new-r107-subject','email':'new-r107-social@example.invalid','email_verified':True}
        with patch('cwic.trust052.enabled',return_value=True),patch('cwic.trust052.consume',return_value=('key','public')),patch('cwic.oidc052.verify_identity',return_value=claims),patch('accounts.auth_throttles.RegisterThrottle.allow_request',return_value=False),patch('accounts.auth_throttles.RegisterThrottle.wait',return_value=60):
            result=oauth(factory.post('/trust/oauth/',data,format='json'))
        self.assertEqual(result.status_code,429)
        self.assertFalse(StudentUser.objects.filter(email=claims['email']).exists())

    def test_provider_registration_rejects_non_boolean_verified_claim(self):
        from rest_framework.test import APIRequestFactory
        from cwic.trust052 import oauth
        factory=APIRequestFactory();data={'provider':'google','identity_token':'synthetic','nonce':'synthetic','register':True}
        claims={'sub':'bad-r107-subject','email':'bad-r107-social@example.invalid','email_verified':1}
        with patch('cwic.trust052.enabled',return_value=True),patch('cwic.trust052.consume',return_value=('key','public')),patch('cwic.oidc052.verify_identity',return_value=claims):
            result=oauth(factory.post('/trust/oauth/',data,format='json'))
        self.assertEqual(result.status_code,401)
        self.assertFalse(StudentUser.objects.filter(email=claims['email']).exists())
