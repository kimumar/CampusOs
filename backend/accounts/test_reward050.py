from datetime import datetime,timezone as tz,timedelta
from decimal import Decimal
from unittest.mock import patch
from django.test import TestCase
from .models import StudentUser,ReferralPartner,ReferralAttribution,SubscriptionPayment,ReferralReward,CampusBusinessSettings
from .subscription_service import verify_recorded_payment
from .reward_policy050 import add_months

class Reward050Tests(TestCase):
    def setUp(self):
        self.user=StudentUser.objects.create_user(email='new050@example.test',password='Synthetic!Pass123',email_verified=True)
        self.partner=ReferralPartner.objects.create(name='TV',university='Test050',reward_program='extended6')
        self.attribution=ReferralAttribution.objects.create(user=self.user,partner=self.partner)
        self.now=datetime(2026,1,1,tzinfo=tz.utc)
    def pay(self,month,plan,ref):
        p=SubscriptionPayment.objects.create(user=self.user,plan=plan,amount_ngn=700 if plan=='monthly' else 2700,external_reference=ref)
        with patch('accounts.subscription_service.timezone.now',return_value=add_months(self.now,month)):
            verify_recorded_payment(p.pk)
        return p
    def test_mixed_exact_and_policy_snapshot(self):
        self.partner.reward_program='former';self.partner.save()
        for i in range(4):self.pay(i,'monthly',f'm-{i}')
        p=self.pay(4,'quarterly','q-1')
        verify_recorded_payment(p.pk)
        self.pay(7,'monthly','m-7')
        self.assertEqual(list(ReferralReward.objects.order_by('period_index').values_list('amount_ngn',flat=True)),[Decimal(200)]*4+[Decimal('333.33')])
    def test_pending_provider_price_snapshot(self):
        p=SubscriptionPayment.objects.create(user=self.user,plan='quarterly',external_reference='q-old',amount_ngn=2700,quoted_amount_ngn=2700)
        CampusBusinessSettings.objects.filter(pk=1).update(quarterly_price_ngn=3000)
        with patch('accounts.subscription_service.timezone.now',return_value=self.now):verify_recorded_payment(p.pk,provider_confirmed=True)
        p.refresh_from_db();self.assertTrue(p.verified)
        self.assertEqual(ReferralReward.objects.get(payment=p).amount_ngn,Decimal('500.00'))
