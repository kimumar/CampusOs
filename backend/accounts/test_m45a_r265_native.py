"""Isolated ORM acceptance: no real provider, payments, or bank calls."""
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.db import transaction
from .models import StudentUser, SubscriptionPayment, CommerceReceiptM01
from .commerce_m01 import record_paystack, claim_paystack_identity, locked_checkout
from .checkout_reconcile_m01 import reconcile_one
from .payment_guard034 import checkout_witness
from cwic.models import DomainEvent

@override_settings(DEBUG=True, CW_TRUST_ENABLED=False, CWIC_CANDIDATE_ENABLED=False, CW_SUBSCRIPTION_PROVIDER_ONLY=True, PAYSTACK_SECRET_KEY='sk_live_synthetic')
class M45AFinancialBoundaries(TestCase):
    def setUp(self):
        self.user=StudentUser.objects.create_user(email='m45a@example.invalid',email_verified=True)
        self.payment=SubscriptionPayment.objects.create(user=self.user,plan='monthly',external_reference='cw_'+'a'*32,amount_ngn=300,quoted_amount_ngn=300,pricing_basis='intro')
    def receipt(self,ref):return dict(reference=ref,amount=30000,currency='NGN',customer={'email':self.user.email},domain='live',id=19,status='success')
    def test_provider_identity_replay_and_conflict(self):
        args=dict(domain='live',provider_id=19,reference=self.payment.external_reference,amount_kobo=30000,account=self.user.pk)
        first=claim_paystack_identity(**args);self.assertEqual(first.pk,claim_paystack_identity(**args).pk)
        for diff in ({'reference':'cwc_'+'b'*32},{'provider_id':20},{'amount_kobo':40000},{'account':'other'}):
            with self.assertRaises(ValueError):claim_paystack_identity(**(args|diff))
        self.assertEqual(DomainEvent.objects.filter(kind='finance.paystack_transaction_identity_m45a').count(),2)
    def test_stale_quote_rejected_before_activation(self):
        expected=checkout_witness(self.payment)
        SubscriptionPayment.objects.filter(pk=self.payment.pk).update(amount_ngn=700,quoted_amount_ngn=700)
        with self.assertRaises(ValueError):locked_checkout(self.payment.pk,expected)
        self.user.refresh_from_db();self.assertIsNone(self.user.paid_until)
    def test_provider_read_race_cannot_release_changed_quote(self):
        def changed(ref):
            SubscriptionPayment.objects.filter(pk=self.payment.pk).update(amount_ngn=700,quoted_amount_ngn=700)
            return self.receipt(ref)|{'status':'failed'}
        self.assertEqual(reconcile_one(self.payment.pk,provider=changed),'superseded')
        self.payment.refresh_from_db();self.assertEqual(self.payment.checkout_resolution,'unresolved')
    def test_settlement_claim_failure_rolls_back_entitlement(self):
        claim_paystack_identity(domain='live',provider_id=19,reference='cwc_'+'b'*32,amount_kobo=30000,account=self.user.pk)
        self.assertEqual(reconcile_one(self.payment.pk,provider=self.receipt),'review')
        self.payment.refresh_from_db();self.user.refresh_from_db();self.assertFalse(self.payment.verified);self.assertIsNone(self.user.paid_until);self.assertFalse(CommerceReceiptM01.objects.filter(payment=self.payment).exists())

    def test_historical_campaign_reference_cannot_be_rebound(self):
        from cwic.services import record_event
        ref='cwc_'+'d'*32
        record_event(key='fixture-campaign',kind='finance.campaign_checkout_verified_r66',payload={'provider_id':91,'reference':ref,'gross_kobo':30000})
        for args in (dict(provider_id=92,reference=ref,amount_kobo=30000),dict(provider_id=91,reference=ref,amount_kobo=40000),dict(provider_id=91,reference=self.payment.external_reference,amount_kobo=30000)):
            with self.assertRaises(ValueError):claim_paystack_identity(domain='live',account=self.user.pk,**args)
        self.assertFalse(DomainEvent.objects.filter(kind='finance.paystack_transaction_identity_m45a').exists())

    def test_owner_role_change_prevents_financial_service_entry(self):
        from .business_m09 import owner
        from .withdrawals_m01 import require_owner
        actor=StudentUser.objects.create_superuser('m45a-owner@example.invalid','SyntheticOnly-947!')
        StudentUser.objects.filter(pk=actor.pk).update(is_superuser=False)
        with transaction.atomic():
            with self.assertRaises(PermissionError):owner(actor,lock=True)
            with self.assertRaises(PermissionError):require_owner(actor)
        self.assertFalse(DomainEvent.objects.filter(kind='finance.student_beneficiary_verified').exists())

    @override_settings(DEBUG=False,CW_M13_PROVIDER_HISTORY_DISCOVERY_ENABLED=True)
    def test_historical_identity_without_bank_or_fee_has_no_financial_side_effect(self):
        from django.utils import timezone
        from .paystack_fee_evidence_r37 import capture_historical_identity
        from cwic.models import JournalEntry
        self.payment.verified=True;self.payment.verified_at=timezone.now()
        self.payment.save(update_fields=['verified','verified_at'])
        row=CommerceReceiptM01.objects.create(user=self.user,payment=self.payment,provider='paystack',reference=self.payment.external_reference,amount_kobo=30000,sandbox=False)
        with patch('accounts.paystack_fee_evidence_r37.verify',return_value=self.receipt(row.reference)|{'fees':0}):
            first=capture_historical_identity(row.pk)
            self.assertEqual(capture_historical_identity(row.pk).pk,first.pk)
        self.assertEqual(DomainEvent.objects.filter(kind='finance.paystack_transaction_identity_m45a').count(),2)
        self.assertFalse(JournalEntry.objects.exists())
        self.user.refresh_from_db();self.assertIsNone(self.user.paid_until)

    @override_settings(DEBUG=False,CW_M13_PROVIDER_HISTORY_DISCOVERY_ENABLED=True)
    def test_historical_readback_rejects_changed_receipt(self):
        from django.utils import timezone
        from .paystack_fee_evidence_r37 import capture_historical_identity
        self.payment.verified=True;self.payment.verified_at=timezone.now()
        self.payment.save(update_fields=['verified','verified_at'])
        row=CommerceReceiptM01.objects.create(user=self.user,payment=self.payment,provider='paystack',reference=self.payment.external_reference,amount_kobo=30000,sandbox=False)
        def changed(ref):
            CommerceReceiptM01.objects.filter(pk=row.pk).update(state='review')
            return self.receipt(ref)
        with patch('accounts.paystack_fee_evidence_r37.verify',side_effect=changed),self.assertRaises(ValueError):capture_historical_identity(row.pk)
        self.assertFalse(DomainEvent.objects.filter(kind='finance.paystack_transaction_identity_m45a').exists())

    def test_claim_rollback_if_second_identity_conflicts(self):
        from cwic.services import record_event
        import hashlib
        ref=self.payment.external_reference
        record_event(key='paystack-reference:live:'+hashlib.sha256(ref.encode()).hexdigest(),kind='finance.paystack_transaction_identity_m45a',payload={'conflict':True})
        with self.assertRaises(ValueError):claim_paystack_identity(domain='live',provider_id=19,reference=ref,amount_kobo=30000,account=self.user.pk)
        self.assertFalse(DomainEvent.objects.filter(key='paystack-transaction:live:19').exists())

    @override_settings(DEBUG=False,CW_M13_PROVIDER_HISTORY_DISCOVERY_ENABLED=True)
    def test_missing_receipt_identity_scan_and_conflicting_claim(self):
        from django.utils import timezone
        from .paystack_fee_evidence_r37 import scan_historical_identities
        from .models import CommerceRecoveryCaseM01,CommerceScanCursorM01,StudentCommissionM01
        from cwic.models import JournalEntry
        self.payment.verified=True;self.payment.verified_at=timezone.now()
        self.payment.save(update_fields=['verified','verified_at'])
        with patch('accounts.worker_run056y.checkpoint'),patch('accounts.paystack_fee_evidence_r37.verify',return_value=self.receipt(self.payment.external_reference)) as provider:
            result=scan_historical_identities(3)
            self.assertEqual(result['verified'],1)
            provider.assert_called_once_with(self.payment.external_reference)
            result=scan_historical_identities(3)
            self.assertEqual(result['already_claimed'],1)
        self.assertTrue(CommerceRecoveryCaseM01.objects.filter(kind='historical_receipt_missing').exists())
        self.assertFalse(CommerceReceiptM01.objects.filter(payment=self.payment).exists())
        before=DomainEvent.objects.filter(kind='finance.paystack_transaction_identity_m45a').count()
        with patch('accounts.worker_run056y.checkpoint'),patch('accounts.paystack_fee_evidence_r37.verify',return_value=self.receipt(self.payment.external_reference)|{'id':99}):
            self.assertEqual(scan_historical_identities(3)['review'],1)
        self.assertTrue(CommerceRecoveryCaseM01.objects.filter(kind='historical_identity_review').exists())
        self.assertEqual(DomainEvent.objects.filter(kind='finance.paystack_transaction_identity_m45a').count(),before)
        self.assertFalse(JournalEntry.objects.exists());self.assertFalse(StudentCommissionM01.objects.exists())
        self.user.refresh_from_db();self.assertIsNone(self.user.paid_until)

    @override_settings(DEBUG=False,CW_M13_PROVIDER_HISTORY_DISCOVERY_ENABLED=True)
    def test_historical_missing_receipt_appearance_invalidates_readback(self):
        from django.utils import timezone
        from .paystack_fee_evidence_r37 import capture_historical_payment_identity
        self.payment.verified=True;self.payment.verified_at=timezone.now()
        self.payment.save(update_fields=['verified','verified_at'])
        def changed(ref):
            CommerceReceiptM01.objects.create(user=self.user,payment=self.payment,provider='paystack',reference=ref,amount_kobo=30000,sandbox=False)
            return self.receipt(ref)
        with patch('accounts.paystack_fee_evidence_r37.verify',side_effect=changed):
            with self.assertRaises(ValueError):capture_historical_payment_identity(self.payment.pk)
        self.assertFalse(DomainEvent.objects.filter(kind='finance.paystack_transaction_identity_m45a').exists())

    @override_settings(CW_STUDENT_CASH_REFERRALS='all')
    def test_cross_provider_legacy_ordinal_does_not_reset_on_replay(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import StudentReferralAttribution,StudentCommissionM01,GooglePurchaseM01,GoogleOrderM01
        from .personal_policy_m13 import accrue_legacy
        now=timezone.now()
        referrer=StudentUser.objects.create_user(email='m45a-referrer@example.invalid',email_verified=True)
        StudentReferralAttribution.objects.create(user=self.user,referrer=referrer)
        self.payment.verified=True;self.payment.verified_at=now;self.payment.save(update_fields=['verified','verified_at'])
        first=CommerceReceiptM01.objects.create(user=self.user,payment=self.payment,provider='paystack',reference=self.payment.external_reference,amount_kobo=30000,sandbox=False)
        purchase_receipt=CommerceReceiptM01.objects.create(user=self.user,provider='google',reference='synthetic-google',sandbox=False)
        purchase=GooglePurchaseM01.objects.create(receipt=purchase_receipt,ciphertext='synthetic')
        order=GoogleOrderM01.objects.create(purchase=purchase,order_id='GPA.synthetic',amount_kobo=30000,state='PROCESSED',service_start=now,service_end=now+timedelta(days=30),event_at=now)
        second=CommerceReceiptM01.objects.create(user=self.user,provider='google_order',reference=order.order_id,amount_kobo=30000,sandbox=False)
        with patch('accounts.personal_policy_m13.legacy_student_reward_allowed',return_value=True):
            one=accrue_legacy(first,referrer,1,5000)
            self.assertIsNotNone(one)
            self.assertEqual(accrue_legacy(first,referrer,1,5000).pk,one.pk)
            self.assertIsNone(accrue_legacy(second,referrer,1,5000))
        self.assertEqual(StudentCommissionM01.objects.count(),1)
