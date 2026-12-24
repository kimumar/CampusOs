from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from .models import StudentUser, CampusBusinessSettings, SubscriptionPayment
from .commercial_m01 import intro_eligible
from .subscription055i import status
from .subscription_service import verify_recorded_payment

@override_settings(CWIC_CANDIDATE_ENABLED=False, CW_TRUST_ENABLED=False, CW_SUBSCRIPTION_PROVIDER_ONLY=True, PAYSTACK_SECRET_KEY='synthetic-no-network', DEBUG=True)
class CommercialM01Integration(TestCase):
    def setUp(self):
        self.user = StudentUser.objects.create_user(email='m01@example.test', email_verified=True, password='SyntheticOnlyM01!')
        self.config = CampusBusinessSettings.current()
    def test_free_access_and_paid_career_denial(self):
        state = status(self.user, self.config)
        self.assertTrue(state['free_local_access'])
        self.assertFalse(state['academic_access'])
        self.assertFalse(state['features']['gigs'])
        self.assertTrue(state['features']['cv']) # R24 Free WorkLife, not paid Gigs
        self.assertEqual(state['plans'][0]['price_ngn'], 300)
    def test_expired_paid_uses_standard_price(self):
        self.user.paid_until = timezone.now() - timedelta(days=1)
        self.user.save(update_fields=['paid_until'])
        self.assertFalse(intro_eligible(self.user))
        self.assertEqual(status(self.user, self.config)['plans'][0]['price_ngn'], 700)
    def test_lifetime_preserved(self):
        self.user.complimentary_lifetime = True
        self.user.save(update_fields=['complimentary_lifetime'])
        state = status(self.user, self.config)
        self.assertTrue(state['lifetime'])
        self.assertTrue(state['academic_access'])
        self.assertFalse(state['intro_eligible'])
        self.assertIsNone(state['billing_url'])
    def test_intro_settlement_idempotent_and_honours_quote(self):
        payment = SubscriptionPayment.objects.create(user=self.user, plan='monthly', amount_ngn=300, quoted_amount_ngn=300, pricing_basis='intro', external_reference='cw_'+'a'*32)
        self.config.monthly_intro_price_ngn = 400
        self.config.save(update_fields=['monthly_intro_price_ngn'])
        with self.assertRaises(ValueError): verify_recorded_payment(payment.pk)
        verify_recorded_payment(payment.pk, provider_confirmed=True)
        self.user.refresh_from_db()
        expiry = self.user.paid_until
        verify_recorded_payment(payment.pk, provider_confirmed=True)
        self.user.refresh_from_db()
        self.assertEqual(self.user.paid_until, expiry)
        self.assertFalse(intro_eligible(self.user))
        self.assertEqual(status(self.user, self.config)['plans'][0]['price_ngn'], 700)
    def test_second_intro_checkout_denied(self):
        self.client.force_login(self.user)
        quote = self.client.get('/billing/').context['quote']
        with patch('accounts.web_portal.initialize', return_value='https://checkout.paystack.com/synthetic') as provider:
            self.assertEqual(self.client.post('/billing/', {'plan':'monthly','quote':quote}).status_code, 302)
            response = self.client.post('/billing/', {'plan':'monthly','quote':quote})
            self.assertContains(response, 'awaiting reconciliation')
            self.assertEqual(provider.call_count, 1)
        self.assertEqual(SubscriptionPayment.objects.filter(user=self.user).count(), 1)
    def test_free_records_account_scoped_and_unverified_denied(self):
        api = APIClient(); api.force_authenticate(user=self.user)
        self.assertEqual(api.get('/api/v1/auth/academic-records/').status_code, 200)
        self.user.email_verified = False
        self.user.save(update_fields=['email_verified'])
        self.assertEqual(api.get('/api/v1/auth/academic-records/').status_code, 403)

    @override_settings(CW_TRUST_DISTRIBUTION='compat-online',CW_SUBSCRIPTION_EXTERNAL_CHECKOUT=True,CAMPUS_WALK_PUBLIC_URL='https://campuswalk.com',PAYSTACK_SECRET_KEY='')
    def test_status_direct_opay_does_not_require_paystack_credentials(self):
        # Synthetic release predicate only, no provider call or live contract claim.
        with patch('accounts.opay_live_m51a.available',return_value=True) as opay, patch('accounts.payment_control_r176.allows',side_effect=lambda channel:channel=='website'):
            state=status(self.user,self.config)
            self.assertTrue(state['provider_checkout_enabled']['opay'])
            self.assertTrue(state['monthly_sales_enabled'])
            self.assertTrue(state['plans'][0]['enabled'])
            self.assertFalse(state['provider_checkout_enabled']['paystack'])
            self.assertEqual(state['billing_url'],'https://campuswalk.com/billing/')
            self.assertFalse(state['provider_recurring_available']['opay'])
            opay.assert_called_once()
            self.client.force_login(self.user)
            page=self.client.get('/billing/')
            self.assertContains(page,'Pay with OPay')
            self.assertNotContains(page,'New online checkout is currently unavailable')
            with override_settings(CW_TRUST_DISTRIBUTION='store'):
                self.assertIsNone(status(self.user,self.config)['billing_url'])
        with patch('accounts.payment_control_r176.allows',side_effect=lambda channel:channel=='website'):
            state=status(self.user,self.config)
            self.assertFalse(state['provider_checkout_enabled']['opay'])
            self.assertIsNone(state['billing_url'])
