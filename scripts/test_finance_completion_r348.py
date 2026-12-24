"""Execute affected production functions with synthetic stores, never provider traffic."""
import sys, unittest
from types import SimpleNamespace as NS, ModuleType
from unittest.mock import Mock, patch
from scripts.test_m30c_r205 import extract

A='backend/accounts/'
def fn(name, module, **env):
    return extract({name},dict(__package__='accounts',**env),path=A+module+'.py')[name]
class FinancialSource(unittest.TestCase):
    def stub(self,name,**values):
        mod=ModuleType(name);mod.__dict__.update(values)
        p=patch.dict(sys.modules,{name:mod});p.start();self.addCleanup(p.stop)
    def test_authoritative_reversals_and_overrefund(self):
        rows=Mock();rows.filter.return_value.order_by.return_value=[1,2]
        verify=Mock(side_effect=[14000,7000])
        f=fn('verified_total','paystack_refund_evidence_r37',PaymentReversal055k=NS(objects=rows),verify_reversal_source=verify)
        p=NS(amount_ngn=700)
        self.assertEqual(f(p),21000);self.assertEqual(verify.call_count,2)
        verify.side_effect=[69000,2000]
        with self.assertRaises(ValueError):f(p)
        verify.side_effect=ValueError('bad journal')
        with self.assertRaises(ValueError):f(p)
    def test_reversal_history_bound(self):
        rows=Mock();rows.filter.return_value.order_by.return_value=list(range(501))
        verify=Mock();f=fn('verified_total','paystack_refund_evidence_r37',PaymentReversal055k=NS(objects=rows),verify_reversal_source=verify)
        with self.assertRaises(ValueError):f(NS(amount_ngn=700))
        verify.assert_not_called()
    def renewal_fixture(self):
        p=NS(pk=1,verified=True,verified_at=1,user_id=7,plan='monthly',external_reference='paystack-invoice',service_starts_at=1,service_ends_at=2,amount_ngn=700)
        row=NS(payment=p,provider_paid_at=1,renewal=NS(user_id=7),transaction_reference=p.external_reference)
        receipt=NS(reference=p.external_reference,user_id=7,amount_kobo=70000,expires_at=2)
        receipt_query=Mock();receipt_query.filter.return_value.first.return_value=receipt
        lines=Mock();lines.filter.return_value.values_list.return_value=[('provider_clearing',70000,0),('deferred_revenue',0,70000)]
        self.stub('cwic.models',JournalLine=NS(objects=lines))
        return fn('_verify_posted_invoice','paystack_live_m01',CommerceReceiptM01=NS(objects=receipt_query)),row,receipt,lines
    def test_renewal_exact_historical_replay(self):
        f,row,receipt,lines=self.renewal_fixture()
        self.assertEqual(f(row),'posted')
        receipt.amount_kobo=30000
        with self.assertRaises(ValueError):f(row)
    def test_renewal_foreign_and_missing_journal(self):
        f,row,receipt,lines=self.renewal_fixture()
        row.payment.user_id=8
        with self.assertRaises(ValueError):f(row)
        row.payment.user_id=7;lines.filter.return_value.values_list.return_value=[]
        with self.assertRaises(ValueError):f(row)
    def test_withdrawal_allocation_exact_owner(self):
        entry=NS(beneficiary_id=7,cash_eligible=True,category='personal_commission',appointment_id=None)
        a=NS(entry=entry,amount_kobo=100)
        query=Mock();query.filter.return_value.select_related.return_value=[a]
        guard=Mock();personal=Mock()
        f=fn('verify_withdrawal_allocations','financial_core_m14',RewardWithdrawalAllocationM14=NS(objects=query),_commercial_withdrawal_guard=guard,_personal_withdrawal_guard=personal,_entry_net=lambda e:100,_allocated=lambda e:100,payout_journal_lines=lambda amount,rows:rows,_payable_account=lambda *a:'payable')
        w=NS(referrer_id=7,amount_kobo=100)
        self.assertEqual(f(w),[{'amount_kobo':100,'account':'payable'}])
        self.assertEqual(personal.call_count,1)
        entry.beneficiary_id=8
        with self.assertRaises(ValueError):f(w)
        entry.beneficiary_id=7;entry.cash_eligible=False
        with self.assertRaises(ValueError):f(w)
        entry.cash_eligible=True;a.amount_kobo=0
        with self.assertRaises(ValueError):f(w)
    def test_commercial_full_agreement_required_before_payout(self):
        s=NS(pk=1,agreement_id=1,agreement=NS(policy_id=3,lead=NS(appointment_id=4,appointment=NS(user_id=7))),commission_kobo=100,zero_advance_id=None,movement_id=2,movement=NS(statement=NS(signed_kobo=1000)))
        query=Mock();query.select_related.return_value.get.return_value=s
        audit=Mock();fee=Mock()
        self.stub('accounts.commercial_audit_r67',agreement_state=audit)
        self.stub('accounts.commercial_advance_r66',bound=lambda *a:None,settlement_processing_fee=fee)
        self.stub('accounts.campaign_checkout_r66',provider_hold=lambda *a:False)
        f=fn('_commercial_withdrawal_guard','financial_core_m14',CommercialSettlementM15=NS(objects=query))
        e=NS(category='commercial_commission',source_type='commercial_settlement',source_key='commercial-settlement:1',source_id=1,beneficiary_id=7,appointment_id=4,policy_id=3,amount_kobo=100)
        self.assertIsNone(f(e));audit.assert_called_once_with(s.agreement)
        audit.side_effect=ValueError('corrupt refund')
        with self.assertRaises(ValueError):f(e)
        audit.side_effect=None;e.beneficiary_id=8
        with self.assertRaises(ValueError):f(e)
    def test_personal_ledger_uses_original_cumulative_reversal_rounding(self):
        class Missing(Exception):pass
        self.stub('django.core.exceptions',ObjectDoesNotExist=Missing)
        self.stub('accounts.personal_policy_m13',expected_amount=lambda *a,**k:5000,source_key=lambda r:('paystack',1))
        partner=Mock();partner.filter.return_value.exists.return_value=False
        self.stub('accounts.models',ReferralAttribution=NS(objects=partner))
        c=NS(pk=2,referrer_id=7,amount_kobo=5000,receipt=NS(provider='paystack',state='verified',user_id=8))
        q=Mock();q.filter.return_value.exists.return_value=False;q.select_related.return_value.get.return_value=c
        net=Mock(return_value=4950);proof=Mock(return_value=(70000,700))
        f=fn('_personal_withdrawal_guard','financial_core_m14',StudentCommissionM01=NS(objects=q),_entry_net=net,_refund_total_for_entry=proof)
        e=NS(category='personal_commission',source_type='student_commission',source_key='personal-commission:2',source_id=2,beneficiary_id=7,amount_kobo=5000)
        self.assertIsNone(f(e))
        net.return_value=4999
        with self.assertRaises(ValueError):f(e)
        net.return_value=4950;proof.side_effect=Missing()
        with self.assertRaises(ValueError):f(e)
    def test_pending_or_wrong_provider_cannot_settle_promotion(self):
        mock=Mock();mock.return_value=NS(user_id=7)
        f=fn('settle_payment','promotions_m15',transaction=NS(atomic=lambda f:f),_locked_redemption=mock,CommercialPromotionRedemptionM15=NS(objects=Mock()))
        for state,provider,ref in [('pending','paystack','cw_a'),('verified','paystack','opay_a'),('verified','opay','cw_a')]:
            p=NS(external_reference=ref);r=NS(state=state,provider=provider,reference=ref)
            with self.assertRaisesRegex(ValueError,'original provider'):f(p,r)
    def test_paystack_wallet_preserves_booked_liability_on_bad_refund(self):
        from scripts.test_opay_wallet_r347 import WalletOrchestration
        h=WalletOrchestration();h.setUp();self.addCleanup(h.doCleanups)
        h.r.receipt.provider='paystack';h.r.receipt.reference=h.f.p.external_reference='cw_'+'a'*32
        h.matches=[]
        h.refunds=[{'payment_id':1,'total':70000}]
        verify=Mock(side_effect=ValueError('unverified refund'))
        self.stub('accounts.paystack_refund_evidence_r37',verified_total=verify)
        r=h.result();self.assertEqual((r['available_kobo'],r['pending_kobo']),(0,5000))
        verify.side_effect=None;verify.return_value=70000
        r=h.result();self.assertEqual((r['available_kobo'],r['pending_kobo']),(0,0))
if __name__=='__main__':unittest.main()
