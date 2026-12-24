"""Portable exact wallet evidence and production orchestration tests; no ORM/traffic."""
import sys, unittest
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace as NS, ModuleType
from unittest.mock import Mock,patch
from accounts.opay_reward_wallet_m51a import verified_wallet_part,inspect_wallet_part
from accounts.opay_contract_m51a import OPayContractError
from accounts.payout_destination_m01 import remaining_commission
from accounts.withdrawal_rules_m01 import balances
from scripts.test_m30c_r205 import extract
NOW=datetime(2026,12,15,12,tzinfo=timezone.utc)
REF='opay_'+'a'*32
class WalletEvidence(unittest.TestCase):
    def setUp(self):
        self.p=NS(pk=1,user_id='buyer',verified=True,verified_at=NOW-timedelta(days=2),plan='monthly',external_reference=REF,amount_ngn=700)
        self.r=NS(pk=2,referrer_id='referrer',amount_kobo=5000,created_at=NOW-timedelta(days=1),policy_binding_id=None,receipt=NS(provider='opay',state='verified',sandbox=False,payment=self.p,payment_id=1,user_id='buyer',reference=REF,amount_kobo=70000))
        self.s=NS(pk=3,settled_at=NOW-timedelta(hours=1),gross_kobo=70000,fee_kobo=1000,net_kobo=69000,deduction_kobo=0,bank_reference='bank')
        self.l=NS(occurred_at=self.s.settled_at,signed_kobo=69000,settlement_id=3,bank_reference='bank')
        self.report={'provider':'opay','settlement':3,'gross_kobo':70000,'net_kobo':69000,'allocation_basis':'exact_provider_itemisation','payments':[{'id':1,'net_kobo':69000}]}
    def verify(self,refund=0):return verified_wallet_part(self.r,self.s,self.l,self.report,refund,NOW)
    def test_exact_credit_and_partial_full_reversal(self):
        self.assertEqual(self.verify(),5000);self.assertEqual(self.verify(14000),4000);self.assertEqual(self.verify(70000),0)
    def test_foreign_malformed_and_sandbox_receipt(self):
        for k,v in [('sandbox',True),('provider','paystack'),('state','review'),('payment_id',4),('user_id','foreign'),('reference','opay_bad'),('amount_kobo',30000)]:
            with self.subTest(k=k),patch.object(self.r.receipt,k,v),self.assertRaises(ValueError):self.verify()
    def test_wrong_payment_or_self_referral(self):
        for k,v in [('verified',False),('plan','quarterly'),('user_id','foreign'),('external_reference','cw_'+'a'*32)]:
            with self.subTest(k=k),patch.object(self.p,k,v),self.assertRaises(ValueError):self.verify()
        with patch.object(self.r,'referrer_id','buyer'),self.assertRaises(ValueError):self.verify()
    def test_bank_identity_or_amount_conflict(self):
        for k,v in [('settlement_id',9),('bank_reference','foreign'),('signed_kobo',68999),('occurred_at',NOW)]:
            with self.subTest(k=k),patch.object(self.l,k,v),self.assertRaises(ValueError):self.verify()
        for k,v in [('fee_kobo',999),('gross_kobo',69999),('deduction_kobo',1),('net_kobo',0)]:
            with self.subTest(k=k),patch.object(self.s,k,v),self.assertRaises(ValueError):self.verify()
    def test_missing_or_foreign_report_and_duplicate_members(self):
        for change in ({'provider':'paystack'},{'settlement':9},{'allocation_basis':'estimated'},{'payments':[{'id':9,'net_kobo':69000}]},{'payments':self.report['payments']*2}):
            with self.subTest(change=change),patch.dict(self.report,change),self.assertRaises(ValueError):self.verify()
    def test_impossible_refunds_and_chronology(self):
        for n in (-1,70001,True,12.5):
            with self.subTest(n=n),self.assertRaises(ValueError):self.verify(n)
        with patch.object(self.r,'created_at',NOW),self.assertRaises(ValueError):self.verify()
        with patch.object(self.p,'verified_at',NOW.replace(tzinfo=None)),self.assertRaises(ValueError):self.verify()
    def test_actual_readback_uses_existing_inspector_and_verified_refund(self):
        bm=ModuleType('cwic.models');bm.BankStatementLine=NS(objects=NS(get=Mock(return_value=self.l)))
        om=ModuleType('accounts.opay_subscription_bank_m51a');om.inspect_reward_credit=Mock(return_value=self.report)
        rm=ModuleType('accounts.paystack_refund_evidence_r37');rm.verified_total=Mock(return_value=14000)
        with patch.dict(sys.modules,{bm.__name__:bm,om.__name__:om,rm.__name__:rm}):
            self.assertEqual(inspect_wallet_part(self.r,self.s,NOW),(4000,self.l.occurred_at))
            om.inspect_reward_credit.assert_called_once_with(3,allow_payment_refunds=True);rm.verified_total.assert_called_once_with(self.p)
            om.inspect_reward_credit.side_effect=OPayContractError('contract not accepted');rm.verified_total.reset_mock();bm.BankStatementLine.objects.get.reset_mock()
            with self.assertRaises(OPayContractError):inspect_wallet_part(self.r,self.s,NOW)
            rm.verified_total.assert_not_called();bm.BankStatementLine.objects.get.assert_not_called()

class Missing(Exception):pass
class WalletOrchestration(unittest.TestCase):
    def setUp(self):
        f=WalletEvidence();f.setUp();self.f=f;self.r=f.r
        def model(**kw):return NS(objects=NS(**kw))
        self.inspect=Mock(return_value=(5000,f.l.occurred_at));self.expected=Mock(return_value=5000)
        self.refunds=[];self.matches=[NS(payment_id=1,settlement=f.s)];self.partners=[];self.ledger=None
        def aggregate0(**kw):return {'n':0}
        def table0(**kw):return NS(aggregate=aggregate0,filter=lambda **kw:NS(aggregate=aggregate0))
        self.modules={}
        def mod(name,**kw):
            m=ModuleType(name);m.__dict__.update(kw);self.modules[name]=m
        mod('django.core.exceptions',ObjectDoesNotExist=Missing)
        mod('accounts.mixed_paystack_r72',bank_evidence=Mock(side_effect=AssertionError('OPay cannot use Paystack inspection')))
        mod('cwic.models',SettlementReversal055m=model(filter=table0))
        mod('accounts.opay_reward_wallet_m51a',inspect_wallet_part=self.inspect)
        self.activation=Mock(return_value=None)
        mod('accounts.financial_core_m14',activation_for=self.activation,_entry_net=lambda e:e.net,wallet_reward_totals=lambda u:{'additional_qualified_kobo':0,'held_reward_kobo':0,'personal_ledger_kobo':0,'withdrawal_hold':False,'open_review_cases':0})
        mod('accounts.policy_invalidation_m09_r33',assert_minimum_current=lambda n:None)
        p=patch.dict(sys.modules,self.modules);p.start();self.addCleanup(p.stop)
        env=dict(__package__='accounts',StudentCommissionM01=model(filter=lambda **kw:NS(select_related=lambda *a:[self.r])),
            PaymentReversal055k=model(filter=lambda **kw:NS(values=lambda *a:NS(annotate=lambda **kw:self.refunds))),
            BankSettlementPayment=model(filter=lambda **kw:NS(select_related=lambda *a:self.matches)),
            ReferralAttribution=model(filter=lambda **kw:NS(values_list=lambda *a,**kw:self.partners)),
            StudentWithdrawalM01=model(filter=table0),StudentRecoveryReceiptM01=model(filter=table0),RewardRecoveryM14=model(filter=table0),
            RewardLedgerEntryM14=model(filter=lambda **kw:NS(first=lambda:self.ledger,only=lambda *a:NS(first=lambda:self.ledger))),
            expected_amount=self.expected,remaining_commission=remaining_commission,balances=balances,Sum=lambda *a:None,timezone=NS(now=lambda:NOW),active_minimum=lambda:(None,100000))
        self.wallet=extract({'wallet'},env,path='backend/accounts/withdrawals_m01.py')['wallet']
    def result(self):return self.wallet(object())
    def test_actual_wallet_exact_verified_legacy(self):
        r=self.result();self.assertEqual((r['qualified_kobo'],r['pending_kobo'],r['available_kobo']),(5000,0,5000));self.inspect.assert_called_once()
    def test_actual_wallet_contract_blocked(self):
        self.inspect.side_effect=OPayContractError('contract gate');r=self.result();self.assertEqual((r['qualified_kobo'],r['pending_kobo'],r['available_kobo']),(0,5000,0))
    def test_no_bank_or_policy_mismatch(self):
        self.matches=[];self.assertEqual(self.result()['available_kobo'],0);self.inspect.assert_not_called()
        self.matches=[NS(payment_id=1,settlement=self.f.s)];self.expected.return_value=0;self.assertEqual(self.result()['available_kobo'],0);self.inspect.assert_not_called()
    def test_partial_refund_exact_or_changed_evidence(self):
        self.refunds=[{'payment_id':1,'total':14000}];self.inspect.return_value=(4000,self.f.l.occurred_at);self.assertEqual(self.result()['available_kobo'],4000)
        self.inspect.return_value=(5000,self.f.l.occurred_at);self.assertEqual(self.result()['available_kobo'],0)
    def test_prospective_ledger_hold_and_release(self):
        self.r.policy_binding_id=8;self.activation.return_value=object();self.assertEqual(self.result()['available_kobo'],0)
        self.ledger=NS(cash_eligible=False,category='personal_commission',source_type='student_commission',source_id=2,beneficiary_id='referrer',amount_kobo=5000,net=5000);self.assertEqual(self.result()['available_kobo'],0)
        self.ledger.cash_eligible=True;self.assertEqual(self.result()['available_kobo'],5000)
        self.ledger.net=4000;self.assertEqual(self.result()['available_kobo'],0)
    def test_sandbox_excluded(self):
        self.r.receipt.sandbox=True;self.assertEqual(self.result()['available_kobo'],0);self.inspect.assert_not_called()

class AllocationGuard(unittest.TestCase):
    def setUp(self):
        f=WalletEvidence();f.setUp();self.r=f.r
        self.entry=NS(category='personal_commission',source_id=2,source_key='personal-commission:2',source_type='student_commission',beneficiary_id='referrer',amount_kobo=5000,metadata={'provider':'opay'})
        self.query=Mock();self.query.select_related.return_value.filter.return_value.first.return_value=self.r
        self.inspect=Mock(return_value=(5000,f.l.occurred_at));self.expected=Mock(return_value=5000)
        self.net=Mock(return_value=5000);self.partner=Mock(return_value=False)
        mods={}
        for name,values in [('django.core.exceptions',{'ObjectDoesNotExist':Missing}),('accounts.personal_policy_m13',{'expected_amount':self.expected}),('accounts.opay_reward_wallet_m51a',{'inspect_wallet_part':self.inspect}),('accounts.models',{'ReferralAttribution':NS(objects=NS(filter=lambda **k:NS(exists=self.partner)))}),('cwic.models',{'BankSettlementPayment':NS(objects=NS(select_related=lambda *a:NS(get=lambda **kw:NS(settlement=f.s))))})]:
            m=ModuleType(name);m.__dict__.update(values);mods[name]=m
        p=patch.dict(sys.modules,mods);p.start();self.addCleanup(p.stop)
        self.guard=extract({'_commercial_withdrawal_guard'},dict(__package__='accounts',StudentCommissionM01=NS(objects=self.query),_entry_net=self.net,timezone=NS(now=lambda:NOW)),path='backend/accounts/financial_core_m14.py')['_commercial_withdrawal_guard']
    def test_actual_guard_on_exact_source(self):self.assertIsNone(self.guard(self.entry));self.inspect.assert_called_once()
    def test_gate_or_stale_refund_blocks_allocation(self):
        self.inspect.side_effect=OPayContractError('contract not accepted')
        with self.assertRaises(ValueError):self.guard(self.entry)
        self.inspect.side_effect=None;self.net.return_value=4000
        with self.assertRaises(ValueError):self.guard(self.entry)
    def test_wrong_beneficiary_or_missing_opay_source(self):
        self.entry.beneficiary_id='foreign'
        with self.assertRaises(ValueError):self.guard(self.entry)
        self.query.select_related.return_value.filter.return_value.first.return_value=None
        with self.assertRaises(ValueError):self.guard(self.entry)
        self.inspect.assert_not_called()
    def test_legacy_nonopay_path_unchanged(self):
        self.entry.metadata={};self.query.select_related.return_value.filter.return_value.first.return_value=None;self.assertIsNone(self.guard(self.entry));self.inspect.assert_not_called()

if __name__=='__main__':unittest.main()
