"""Staged Django tests: synthetic evidence, no live requests."""
from unittest.mock import patch
from django.test import TestCase,override_settings
from .models import StudentUser,SubscriptionPayment,CommerceReceiptM01
from .opay_live_m51a import require_live_evidence
from .opay_contract_m51a import OPayContractError
from .commerce_m01 import settle_live_checkout
from .opay_checkout_m51a import pending

@override_settings(CW_OPAY_LIVE_ENABLED=True)
class LiveOPayFinancialGate(TestCase):
    def setUp(self):
        self.user=StudentUser.objects.create_user(email='live-opay@example.test',password='SyntheticOnly!',email_verified=True)
        self.payment=SubscriptionPayment.objects.create(user=self.user,plan='monthly',amount_ngn=300,quoted_amount_ngn=300,pricing_basis='intro',external_reference='opay_'+'a'*32)
    def test_config_cannot_enable_live(self):
        with self.assertRaises(OPayContractError):require_live_evidence(self.payment)
    def test_sandbox_evidence_rejected_even_with_contract(self):
        CommerceReceiptM01.objects.create(user=self.user,payment=self.payment,provider='opay',sandbox=True,reference=self.payment.external_reference,amount_kobo=30000,state='verified')
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            with self.assertRaises(OPayContractError):require_live_evidence(self.payment)
    def test_live_receipt_without_order_proof_cannot_activate(self):
        CommerceReceiptM01.objects.create(user=self.user,payment=self.payment,provider='opay',sandbox=False,reference=self.payment.external_reference,amount_kobo=30000,state='pending')
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            with self.assertRaises(OPayContractError):settle_live_checkout(self.payment,'opay')
        self.payment.refresh_from_db();self.assertFalse(self.payment.verified)
    def test_unaccepted_live_receipt_does_not_release_hold(self):
        self.payment.verified=True;self.payment.checkout_resolution='settled';self.payment.save(update_fields=['verified','checkout_resolution'])
        CommerceReceiptM01.objects.create(user=self.user,payment=self.payment,provider='opay',sandbox=False,reference=self.payment.external_reference,amount_kobo=30000,state='verified')
        self.assertTrue(pending(self.user))
