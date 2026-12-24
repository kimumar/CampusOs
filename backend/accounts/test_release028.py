from datetime import timedelta
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from accounts.models import StudentUser, ReferralPartner, ReferralAttribution, SubscriptionPayment, ReferralReward
from accounts.subscription_service import verify_recorded_payment

class Release028Tests(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_user(email='owner028@example.com',password='SecurePassword028#',email_verified=True)
        self.partner=ReferralPartner.objects.create(code='UNIA028',name='Partner A',university='University A',owner_user=self.owner)
        self.student=StudentUser.objects.create_user(email='student028@example.com',password='SecurePassword028#',email_verified=True)
        ReferralAttribution.objects.create(user=self.student,partner=self.partner)

    def test_active_partner_exclusive_case_insensitive(self):
        with self.assertRaises(ValidationError):
            ReferralPartner.objects.create(code='UNIB028',name='Partner B',university='university a')
        self.assertEqual(ReferralPartner.objects.count(),1)

    def test_inactive_other_partner_allowed(self):
        ReferralPartner.objects.create(code='UNIB028',name='Partner B',university='university a',active=False)
        self.assertEqual(ReferralPartner.objects.count(),2)

    def test_three_commissions_then_stop_and_idempotent(self):
        rewards=[]
        for i in range(4):
            payment=SubscriptionPayment.objects.create(user=self.student,plan='monthly',external_reference=f'028-{i}',amount_ngn=700)
            verify_recorded_payment(payment.pk)
            verify_recorded_payment(payment.pk)
            rewards=list(ReferralReward.objects.filter(user=self.student).order_by('period_index').values_list('amount_ngn',flat=True))
        self.assertEqual(rewards,[300,200,100])

    def test_nonverified_payment_no_rewards(self):
        SubscriptionPayment.objects.create(user=self.student,plan='monthly',external_reference='028-unverified',amount_ngn=700)
        self.assertFalse(ReferralReward.objects.exists())

    def test_payout_deadline_and_overdue_state(self):
        payment=SubscriptionPayment.objects.create(user=self.student,plan='monthly',external_reference='028-payout',amount_ngn=700)
        verify_recorded_payment(payment.pk)
        payment.refresh_from_db()
        reward=ReferralReward.objects.get(payment=payment)
        self.assertIsNotNone(reward.payout_due_at)
        self.assertGreater(reward.payout_due_at,payment.verified_at)
        self.assertFalse(reward.payout_overdue)
        SubscriptionPayment.objects.filter(pk=payment.pk).update(verified_at=timezone.now()-timedelta(days=30))
        reward.payment.refresh_from_db()
        self.assertTrue(reward.payout_overdue)
        reward.paid_out=True
        self.assertFalse(reward.payout_overdue)

    def test_complimentary_no_rewards(self):
        self.student.complimentary_lifetime=True
        self.student.save(update_fields=['complimentary_lifetime'])
        payment=SubscriptionPayment.objects.create(user=self.student,plan='quarterly',external_reference='028-complimentary',amount_ngn=2700)
        verify_recorded_payment(payment.pk)
        self.assertFalse(ReferralReward.objects.exists())
