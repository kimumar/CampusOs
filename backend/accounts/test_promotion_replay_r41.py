"""Synthetic database acceptance for the exact R41 promotion replay paths."""
import hashlib
from datetime import timedelta
from django.test import TestCase,override_settings
from django.utils import timezone
from .models import StudentUser,BusinessPolicyM09,CommercialPromotionM15,CommercialPromotionRedemptionM15,SubscriptionPayment,CommerceReceiptM01
from .promotions_m15 import settle_payment,reconcile_refunds
from cwic.finance052 import post_verified_payment
from cwic.finance055k import record_reversal
from cwic.models import FinanceAttachment,JournalLine

@override_settings(CW_TRUST_ENABLED=False,CWIC_CANDIDATE_ENABLED=True,CW_OWNER_MFA_REQUIRED=False)
class PromotionReplayR41(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser('r41-promo-owner@example.invalid')
        self.user=StudentUser.objects.create_user('r41-promo-user@example.invalid',email_verified=True)
        self.now=timezone.now()-timedelta(minutes=10)
        policy=BusinessPolicyM09.objects.create(configuration={},effective_at=self.now,actor=self.owner,reason='Synthetic only')
        self.campaign=CommercialPromotionM15.objects.create(code='R41TEST',title='Synthetic promotion',policy=policy,fixed_discount_kobo=10000,budget_kobo=100000,reserved_kobo=10000,starts_at=self.now,ends_at=self.now+timedelta(days=1),created_by=self.owner,reason='Synthetic only')
        self.payment=SubscriptionPayment.objects.create(user=self.user,plan='monthly',external_reference='cw_'+'4'*32,amount_ngn=600,verified=True,verified_at=self.now)
        post_verified_payment(self.payment)
        self.redemption=CommercialPromotionRedemptionM15.objects.create(campaign=self.campaign,user=self.user,payment=self.payment,reference=self.payment.external_reference,base_amount_kobo=70000,discount_kobo=10000,charged_amount_kobo=60000,expires_at=self.now+timedelta(hours=1))
        self.receipt=CommerceReceiptM01.objects.create(provider='paystack',reference=self.payment.external_reference,user=self.user,payment=self.payment,sandbox=False,amount_kobo=60000)
    def test_exact_settlement_replay_rejects_tampering(self):
        row=settle_payment(self.payment,self.receipt)
        self.assertEqual(settle_payment(self.payment,self.receipt).pk,row.pk)
        JournalLine.objects.filter(entry__reference=f'm15-promo-discount:{row.pk}',account='subscription_revenue').update(credit_kobo=9999)
        with self.assertRaises(ValueError):settle_payment(self.payment,self.receipt)
        self.campaign.refresh_from_db();self.assertEqual(self.campaign.spent_kobo,10000)
    def test_refund_rotation_rejects_inconsistent_source(self):
        row=settle_payment(self.payment,self.receipt)
        content=b'synthetic refund evidence';digest=hashlib.sha256(content).hexdigest()
        FinanceAttachment.objects.create(sha256=digest,content=content,content_type='text/plain',size=len(content),uploaded_by=self.owner)
        reversal=record_reversal(actor=self.owner,payment_reference=self.payment.external_reference,reference='r41-promo-refund',kind='refund',amount=30000,occurred_at=self.now+timedelta(minutes=1),evidence=digest)
        self.assertEqual(reconcile_refunds()['reversed'],1)
        row.refresh_from_db();self.assertEqual(row.reversed_kobo,5000)
        self.assertEqual(reconcile_refunds()['reversed'],0)
        JournalLine.objects.filter(entry__reference=f'reversal:{reversal.pk}',account='provider_clearing').update(credit_kobo=29999)
        self.assertEqual(reconcile_refunds()['reversed'],0)
        row.refresh_from_db();self.assertEqual(row.state,'review')
        self.campaign.refresh_from_db();self.assertEqual(self.campaign.spent_kobo,5000)


    def test_pending_receipt_cannot_spend_promotion_budget(self):
        self.receipt.state='pending';self.receipt.save(update_fields=['state'])
        with self.assertRaises(ValueError):settle_payment(self.payment,self.receipt)
        self.campaign.refresh_from_db();self.assertEqual(self.campaign.spent_kobo,0)
        self.assertEqual(self.campaign.reserved_kobo,10000)

    def test_original_receipt_journal_required_for_refund_consumers(self):
        from .paystack_refund_evidence_r37 import verified_total
        settle_payment(self.payment,self.receipt)
        content=b'R348 synthetic original receipt journal test';digest=hashlib.sha256(content).hexdigest()
        FinanceAttachment.objects.create(sha256=digest,content=content,content_type='text/plain',size=len(content),uploaded_by=self.owner)
        record_reversal(actor=self.owner,payment_reference=self.payment.external_reference,reference='r348-original-receipt-test',kind='refund',amount=30000,occurred_at=self.now+timedelta(minutes=1),evidence=digest)
        self.assertEqual(verified_total(self.payment),30000)
        JournalLine.objects.filter(entry__reference=f'receipt:{self.payment.pk}',account='provider_clearing').update(debit_kobo=59999)
        with self.assertRaises(ValueError):verified_total(self.payment)
