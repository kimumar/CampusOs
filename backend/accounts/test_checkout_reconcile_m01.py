from datetime import timedelta
from django.test import TestCase, override_settings
from django.utils import timezone
from .models import StudentUser, SubscriptionPayment
from .checkout_reconcile_m01 import reconcile_one
from .commercial_m01 import pending_checkout
from .paystack_service import PaystackUnavailable

@override_settings(CWIC_CANDIDATE_ENABLED=False, CW_TRUST_ENABLED=False, CW_SUBSCRIPTION_PROVIDER_ONLY=True, DEBUG=True)
class CheckoutReconcileM01(TestCase):
    def setUp(self):
        self.user=StudentUser.objects.create_user(email='checkout-m01@example.test',email_verified=True)
        self.payment=SubscriptionPayment.objects.create(user=self.user,plan='monthly',amount_ngn=300,quoted_amount_ngn=300,pricing_basis='intro',external_reference='cw_'+'c'*32)
    def provider(self,status):
        return lambda ref:dict(reference=ref,status=status,amount=30000,currency='NGN',customer={'email':self.user.email},domain='live',id=12)
    def test_confirmed_failure_releases_checkout_without_access(self):
        self.assertTrue(pending_checkout(self.user))
        self.assertEqual(reconcile_one(self.payment.pk,provider=self.provider('failed')),'retryable')
        self.assertFalse(pending_checkout(self.user));self.user.refresh_from_db();self.assertIsNone(self.user.paid_until)
    def test_abandoned_stays_blocked(self):
        self.assertEqual(reconcile_one(self.payment.pk,provider=self.provider('abandoned')),'unresolved')
        self.assertTrue(pending_checkout(self.user))
    def test_success_idempotent(self):
        self.assertEqual(reconcile_one(self.payment.pk,provider=self.provider('success')),'settled')
        self.user.refresh_from_db();expiry=self.user.paid_until
        self.assertIsNotNone(expiry);self.assertEqual(reconcile_one(self.payment.pk,provider=self.provider('success')),'settled')
        self.user.refresh_from_db();self.assertEqual(self.user.paid_until,expiry)
    def test_other_account_cannot_query(self):
        other=StudentUser.objects.create_user(email='other-checkout@example.test',email_verified=True)
        self.assertEqual(reconcile_one(self.payment.pk,user_id=other.pk,provider=self.provider('success')),'not_found')
        self.payment.refresh_from_db();self.assertIsNone(self.payment.checkout_checked_at)
    def test_timeout_and_throttle(self):
        def unavailable(ref):raise PaystackUnavailable('synthetic')
        self.assertEqual(reconcile_one(self.payment.pk,provider=unavailable),'provider_unavailable')
        self.assertEqual(reconcile_one(self.payment.pk,provider=self.provider('success')),'throttled')
        self.assertTrue(pending_checkout(self.user))
    def test_late_conflicting_intro_success_requires_review(self):
        self.assertEqual(reconcile_one(self.payment.pk,provider=self.provider('failed')),'retryable')
        self.user.paid_until=timezone.now()+timedelta(days=30);self.user.save(update_fields=['paid_until'])
        SubscriptionPayment.objects.filter(pk=self.payment.pk).update(checkout_checked_at=timezone.now()-timedelta(minutes=6))
        self.assertEqual(reconcile_one(self.payment.pk,provider=self.provider('success')),'review')
        self.payment.refresh_from_db();self.assertFalse(self.payment.verified)
