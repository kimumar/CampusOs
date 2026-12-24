from django.test import TestCase,override_settings
from django.utils import timezone
from .models import StudentUser,CampusBusinessSettings,SubscriptionPayment
from .subscription055i import status
from .subscription_service import verify_recorded_payment,_add_months

@override_settings(CW_SUBSCRIPTION_PROVIDER_ONLY=True,CWIC_CANDIDATE_ENABLED=False,CW_TRUST_ENABLED=False)
class Plans056Tests(TestCase):
    def test_quote_survives_retirement_and_price_change(self):
        user=StudentUser.objects.create_user(email='retire056@example.test',email_verified=True)
        cfg=CampusBusinessSettings.current()
        quote=cfg.quarterly_price_ngn
        payment=SubscriptionPayment.objects.create(user=user,plan='quarterly',amount_ngn=quote,quoted_amount_ngn=quote,external_reference='cw_'+'b'*32)
        cfg.quarterly_sales_enabled=False;cfg.quarterly_price_ngn=3000;cfg.save()
        self.assertFalse(next(p for p in status(user,cfg)['plans'] if p['key']=='quarterly')['enabled'])
        verify_recorded_payment(payment.pk,provider_confirmed=True)
        user.refresh_from_db();payment.refresh_from_db()
        self.assertEqual(payment.service_ends_at,_add_months(payment.service_starts_at,3));self.assertEqual(user.paid_until,payment.service_ends_at)
        verify_recorded_payment(payment.pk,provider_confirmed=True);user.refresh_from_db();self.assertEqual(user.paid_until,payment.service_ends_at)
