"""Django integration tests prepared for isolated Windows/CI execution; no provider network."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from .models import StudentUser,SubscriptionPayment,CommerceReceiptM01,StudentCommissionM01,StudentReferralAttribution
from .commerce_m01 import record_paystack
from .google_billing_m01 import verify_purchase,binding
from .commerce_rules_m01 import PRODUCT,BASE_PLAN,INTRO_OFFER

@override_settings(DEBUG=True,CW_COMMERCE_SANDBOX=True,CW_GOOGLE_BILLING_SANDBOX=True,CWIC_CANDIDATE_ENABLED=False,CW_TRUST_ENABLED=False,CW_SUBSCRIPTION_PROVIDER_ONLY=True,CW_STUDENT_CASH_REFERRALS='all')
class UnifiedCommerceIntegration(TestCase):
    def setUp(self):
        self.user=StudentUser.objects.create_user(email='commerce@example.test',email_verified=True)
        self.ref=StudentUser.objects.create_user(email='referrer@example.test',email_verified=True)
        StudentReferralAttribution.objects.create(user=self.user,referrer=self.ref)
        self.config=override_settings(CW_COMMERCE_SANDBOX_ACCOUNT=str(self.user.pk));self.config.enable();self.addCleanup(self.config.disable)
        self.payment=SubscriptionPayment.objects.create(user=self.user,plan='monthly',external_reference='cw_'+'a'*32,amount_ngn=300,quoted_amount_ngn=300,pricing_basis='intro')
    def receipt(self,domain):return {'status':'success','domain':domain,'id':12,'reference':self.payment.external_reference,'currency':'NGN','amount':30000,'customer':{'email':self.user.email}}
    @override_settings(PAYSTACK_SECRET_KEY='sk_test_synthetic')
    def test_paystack_test_isolated_and_idempotent(self):
        record_paystack(self.payment,self.receipt('test'));record_paystack(self.payment,self.receipt('test'))
        self.user.refresh_from_db();self.payment.refresh_from_db();self.assertIsNone(self.user.paid_until);self.assertFalse(self.payment.verified);self.assertEqual(CommerceReceiptM01.objects.count(),1);self.assertEqual(StudentCommissionM01.objects.count(),0)
    @override_settings(PAYSTACK_SECRET_KEY='sk_test_synthetic')
    def test_receipt_amount_conflict_rejected_on_replay(self):
        row=record_paystack(self.payment,self.receipt('test'))
        CommerceReceiptM01.objects.filter(pk=row.pk).update(amount_kobo=29999)
        with self.assertRaises(ValueError):record_paystack(self.payment,self.receipt('test'))
        self.assertEqual(CommerceReceiptM01.objects.count(),1)
    @override_settings(PAYSTACK_SECRET_KEY='sk_test_synthetic',CW_COMMERCE_SANDBOX=False)
    def test_paystack_test_cannot_activate_unapproved_account(self):
        with self.assertRaises(ValueError):record_paystack(self.payment,self.receipt('test'))
    @override_settings(PAYSTACK_SECRET_KEY='sk_live_synthetic')
    def test_live_verified_payment_accrues_only_once(self):
        from .subscription_service import verify_recorded_payment
        p=verify_recorded_payment(self.payment.pk,provider_confirmed=True)
        record_paystack(p,self.receipt('live'));record_paystack(p,self.receipt('live'))
        self.assertEqual(StudentCommissionM01.objects.get().amount_kobo,5000)
    def test_google_test_does_not_grant_real_access(self):
        data={'testPurchase':{},'externalAccountIdentifiers':{'obfuscatedExternalAccountId':binding(self.user)},'subscriptionState':'SUBSCRIPTION_STATE_ACTIVE','acknowledgementState':'ACKNOWLEDGEMENT_STATE_ACKNOWLEDGED','lineItems':[{'productId':PRODUCT,'offerDetails':{'basePlanId':BASE_PLAN,'offerId':INTRO_OFFER},'expiryTime':(timezone.now()+timedelta(days=1)).isoformat(),'autoRenewingPlan':{}}]}
        with patch('accounts.google_billing_m01.publisher',return_value=data):
            result=verify_purchase(self.user,'synthetic-token')
            self.assertTrue(result['sandbox']);self.assertTrue(result['preview_access']);self.user.refresh_from_db();self.assertIsNone(self.user.paid_until)
            del data['testPurchase']
            with self.assertRaises(ValueError):verify_purchase(self.user,'other-token')
