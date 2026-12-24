from django.test import TestCase
from .models import StudentUser, ReferralPartner, ReferralAttribution, ReferralReward, SubscriptionPayment, CampusBusinessSettings
from .subscription_service import verify_recorded_payment

class M06ReferralLedgerTests(TestCase):
    def setUp(self):
        self.student = StudentUser.objects.create_user(email="m06-student@example.test", password="LongTestPassword#123", email_verified=True)
        self.partner = ReferralPartner.objects.create(code="M06TV", name="Test TV", university="Test University")
        ReferralAttribution.objects.create(user=self.student, partner=self.partner)

    def pay(self, index, plan):
        amounts = {"monthly": 700, "quarterly": 2700}
        payment = SubscriptionPayment.objects.create(user=self.student, plan=plan,
            external_reference=f"m06-{plan}-{index}", amount_ngn=amounts[plan])
        verify_recorded_payment(payment.pk)
        return payment

    def test_prices(self):
        config = CampusBusinessSettings.current()
        self.assertEqual((config.monthly_price_ngn, config.quarterly_price_ngn), (700, 2700))

    def test_three_monthly_commissions_fourth_zero_and_idempotency(self):
        payments = [self.pay(i, "monthly") for i in range(1, 5)]
        verify_recorded_payment(payments[1].pk)
        self.assertEqual(list(ReferralReward.objects.filter(user=self.student).order_by("period_index").values_list("amount_ngn", flat=True)), [300, 200, 100])

    def test_first_quarterly_period_only(self):
        for i in range(1, 5): self.pay(i, "quarterly")
        self.assertEqual(list(ReferralReward.objects.filter(user=self.student).order_by("period_index").values_list("amount_ngn", flat=True)), [600])

    def test_mixed_plan_counts_as_paid_period_not_calendar_month(self):
        self.pay(1, "monthly")
        self.pay(2, "quarterly")
        self.pay(3, "monthly")
        self.assertEqual(list(ReferralReward.objects.filter(user=self.student).order_by("period_index").values_list("amount_ngn", flat=True)), [300, 600, 200])

    def test_unverified_payment_never_creates_commission(self):
        SubscriptionPayment.objects.create(user=self.student, plan="monthly", external_reference="m06-pending", amount_ngn=1000)
        self.assertFalse(ReferralReward.objects.exists())
