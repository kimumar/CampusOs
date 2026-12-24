"""Synthetic disposable database tests. Never enable provider traffic."""
import hashlib
from unittest.mock import patch
from datetime import timedelta
from django.utils import timezone
from cwic.models import BankSettlement, BankStatementLine, DomainEvent, JournalEntry
from cwic.finance053 import match_settlement
from django.test import TestCase, override_settings
from . import test_opay_reversal_m51a_orm as fixture
from . import opay_subscription_bank_m51a as bank

@override_settings(CW_TRUST_ENABLED=False,CW_OWNER_MFA_REQUIRED=False)
class OPaySubscriptionBank(TestCase):
    def setUp(self):
        fixture.OPayFinalReversal.setUp(self)
        self.row.state='verified';self.row.save(update_fields=['state'])
        self.line=BankStatementLine.objects.create(fingerprint=hashlib.sha256(b'synthetic-bank').hexdigest(),bank_reference='synthetic-bank',occurred_at=timezone.now()-timedelta(seconds=1),signed_kobo=69000,imported_by=self.owner)
        self.args=dict(actor=self.owner,payment_reference=self.p.external_reference,statement_id=self.line.pk,order='1234567',gross=70000,fee=1000,net=69000,report_digest=self.digests[0],bank_digest=self.digests[1],attested=True)
    def test_bank_gate_disabled(self):
        with self.assertRaises(ValueError):bank.fund(**self.args)
        self.assertFalse(BankSettlement.objects.exists())
    def test_bank_post_replay(self):
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            first=bank.fund(**self.args);second=bank.fund(**self.args)
        self.line.refresh_from_db();self.assertEqual((first.pk,second.pk,self.line.settlement_id),(first.pk,first.pk,first.pk))
        self.assertEqual(BankSettlement.objects.count(),1)
        self.assertEqual(sorted(JournalEntry.objects.get(reference=f'bank-settlement:{first.pk}').lines.values_list('account','debit_kobo','credit_kobo')),sorted([('bank',69000,0),('processing_expense',1000,0),('provider_clearing',0,70000)]))
    def test_bank_generic_writer_cannot_bypass(self):
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            with self.assertRaises(ValueError):match_settlement(actor=self.owner,reference='generic',bank_reference=self.line.bank_reference,settled_at=self.line.occurred_at,gross=70000,fee=1000,net=69000,evidence=self.digests[1],payment_refs=[self.p.external_reference])
    def test_bank_writer_failure_rolls_back(self):
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('cwic.finance053.post_journal',side_effect=ValueError('synthetic failure')):
            with self.assertRaises(ValueError):bank.fund(**self.args)
        self.assertFalse(DomainEvent.objects.filter(kind=bank.KIND).exists());self.assertFalse(BankSettlement.objects.exists())
    def test_bank_adverse_receipt(self):
        self.row.state='review';self.row.save(update_fields=['state'])
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            with self.assertRaises(ValueError):bank.fund(**self.args)

    def test_reward_capture_and_revalidation(self):
        from .settled_evidence_m13 import capture, complete_current_history
        from .financial_core_m14 import _verify_evidence
        from .models import SettledPaymentEvidenceM13
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            settlement=bank.fund(**self.args)
            first=capture(self.owner,'opay',settlement.pk)
            second=capture(self.owner,'opay',settlement.pk)
            self.assertEqual((first['captured'],second['captured'],first['payable']),(1,0,False))
            evidence=SettledPaymentEvidenceM13.objects.get(provider='opay',source_id=self.p.pk)
            self.assertEqual(_verify_evidence(evidence).pk,self.p.pk)
            self.assertEqual(complete_current_history(self.user.pk)[0]['provider'],'opay')
            with self.assertRaises(ValueError):capture(self.owner,'paystack',settlement.pk)

    def test_reward_capture_adverse_hold(self):
        from .settled_evidence_m13 import capture
        from .models import SettledPaymentEvidenceM13
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            settlement=bank.fund(**self.args)
            self.row.state='review';self.row.save(update_fields=['state'])
            with self.assertRaises(ValueError):capture(self.owner,'opay',settlement.pk)
        self.assertFalse(SettledPaymentEvidenceM13.objects.filter(provider='opay').exists())

    def test_reward_gate_disabled_after_credit(self):
        from .settled_evidence_m13 import capture
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):settlement=bank.fund(**self.args)
        with self.assertRaises(ValueError):capture(self.owner,'opay',settlement.pk)

    def test_reward_rejects_conflicting_statement(self):
        from .settled_evidence_m13 import capture
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            settlement=bank.fund(**self.args)
            BankStatementLine.objects.filter(pk=self.line.pk).update(signed_kobo=68999)
            with self.assertRaises(ValueError):capture(self.owner,'opay',settlement.pk)

    def test_wallet_exact_readback_and_contract_hold(self):
        from .models import StudentUser,StudentCommissionM01
        from .opay_reward_wallet_m51a import inspect_wallet_part
        from .withdrawals_m01 import wallet
        ref=StudentUser.objects.create_user(email='opay-referrer@example.test',email_verified=True)
        commission=StudentCommissionM01.objects.create(receipt=self.row,referrer=ref,period=2,amount_kobo=5000)
        StudentCommissionM01.objects.filter(pk=commission.pk).update(created_at=self.p.verified_at+timedelta(seconds=1))
        commission.refresh_from_db()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            settlement=bank.fund(**self.args)
            self.assertEqual(inspect_wallet_part(commission,settlement,timezone.now()),(5000,self.line.occurred_at))
            # Frozen pricing/attribution rules have their own integration suite.
            # Isolate actual bank proof plus wallet aggregation here.
            with patch('accounts.withdrawals_m01.expected_amount',return_value=5000):
                self.assertEqual(wallet(ref)['qualified_kobo'],5000)
                self.row.state='review';self.row.save(update_fields=['state'])
                self.assertEqual(wallet(ref)['qualified_kobo'],0)
                self.row.state='verified';self.row.save(update_fields=['state'])
        with patch('accounts.withdrawals_m01.expected_amount',return_value=5000):
            result=wallet(ref)
            self.assertEqual((result['qualified_kobo'],result['pending_kobo']),(0,5000))

    def test_owner_subscription_summary_excludes_sandbox_and_unbound_bank(self):
        from .models import CommerceReceiptM01,SubscriptionPayment
        from .provider_finance_summary_m51a import subscription_summary
        other=SubscriptionPayment.objects.create(user=self.user,plan='monthly',external_reference='cw_'+'a'*32,amount_ngn=300,verified=True,verified_at=self.p.verified_at)
        CommerceReceiptM01.objects.create(provider='paystack',reference=other.external_reference,user=self.user,payment=other,sandbox=False,amount_kobo=30000,state='verified')
        CommerceReceiptM01.objects.create(provider='paystack',reference='cw_'+'c'*32,user=self.user,sandbox=True,amount_kobo=30000,state='verified')
        before={r['provider']:r for r in subscription_summary()}
        self.assertEqual((before['opay']['verified'],before['opay']['unallocated'],before['opay']['fee_kobo']),(1,1,0))
        self.assertEqual((before['paystack']['verified'],before['paystack']['unallocated_kobo']),(1,30000))
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):bank.fund(**self.args)
        after={r['provider']:r for r in subscription_summary()}
        self.assertEqual((after['opay']['allocated'],after['opay']['unallocated'],after['opay']['settlements'],after['opay']['fee_kobo'],after['opay']['net_kobo']),(1,0,1,1000,69000))
        BankStatementLine.objects.filter(pk=self.line.pk).update(signed_kobo=68999)
        invalid={r['provider']:r for r in subscription_summary()}
        self.assertEqual((invalid['opay']['allocated'],invalid['opay']['settlements'],invalid['opay']['fee_kobo']),(1,0,0))
