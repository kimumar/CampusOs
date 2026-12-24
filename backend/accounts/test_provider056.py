from django.test import TestCase,override_settings
from .models import StudentUser,SubscriptionPayment,CampusBusinessSettings
from .subscription_service import verify_recorded_payment

@override_settings(CW_SUBSCRIPTION_PROVIDER_ONLY=True,CWIC_CANDIDATE_ENABLED=False,CW_TRUST_ENABLED=False)
class Provider056Tests(TestCase):
    def test_provider_only_preserves_prior_rights(self):
        user=StudentUser.objects.create_user(email='provider056@example.test',email_verified=True,complimentary_lifetime=True)
        amount=CampusBusinessSettings.current().monthly_price_ngn
        payment=SubscriptionPayment.objects.create(user=user,plan='monthly',amount_ngn=amount,quoted_amount_ngn=amount,external_reference='cw_'+'a'*32)
        with self.assertRaises(ValueError):verify_recorded_payment(payment.pk)
        payment.refresh_from_db();self.assertFalse(payment.verified)
        user.refresh_from_db();self.assertIsNone(user.paid_until);self.assertTrue(user.complimentary_lifetime)
        verify_recorded_payment(payment.pk,provider_confirmed=True)
        user.refresh_from_db();expiry=user.paid_until
        verify_recorded_payment(payment.pk)
        user.refresh_from_db();self.assertEqual(user.paid_until,expiry);self.assertTrue(user.complimentary_lifetime)
