"""Focused portable behavior tests; no assertion of Django/DB/provider acceptance."""
import ast
from pathlib import Path
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace, ModuleType
from unittest.mock import Mock, patch
import unittest
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from accounts.campaign_accounting_m27a import agreement_period_review,period_delta,direct_projection,commission_totals,receipt_partition
from accounts.campaign_finance_rules_r65 import balances
from accounts.r12_rules import recovery_lines

def source_function(path,name,namespace):
    tree=ast.parse((ROOT/path).read_text())
    node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),namespace)
    return namespace[name]

class Accounting(unittest.TestCase):
    def test_historical_delivery_recognition_is_not_rewritten(self):
        end=datetime(2026,1,6,tzinfo=timezone.utc)
        early={'recognized_at':end-timedelta(days=1),'gross_kobo':700000}
        ontime={'recognized_at':end,'gross_kobo':200000}
        self.assertTrue(agreement_period_review([early,ontime],end))
        self.assertFalse(agreement_period_review([ontime],end))
        self.assertTrue(agreement_period_review([ontime],None))
        self.assertFalse(agreement_period_review([],None))
        self.assertEqual(early['gross_kobo'],700000)
    def test_reviewed_period_chronological_refund_and_final_recognition(self):
        start=datetime(2026,1,1,tzinfo=timezone.utc);end=start+timedelta(days=5)
        ops=[('receive',900000,'')];s=balances(900000,0,ops)
        first=period_delta(900000,s,start,end,start+timedelta(days=2));self.assertEqual(first,360000)
        ops.extend([('recognize_period',first,''),('refund',450000,'fee')]);s=balances(900000,0,ops)
        self.assertEqual((s['earned_refund'],s['deferred']),(360000,450000))
        final=period_delta(900000,s,start,end,end);self.assertEqual(final,450000)
        s=balances(900000,0,ops+[('recognize_period',final,'')]);self.assertEqual((s['net_revenue'],s['deferred']),(450000,0))
        with self.assertRaises(ValueError):period_delta(900000,s,start,end,end)
    def test_cost_recovery_uses_only_actual_verified_credit_amount(self):
        self.assertEqual(recovery_lines('tax',100,50,200),[('bank',100,0),('tax_expense',0,100)])
        self.assertEqual(recovery_lines('direct_cost',25,75,100),[('bank',25,0),('commercial_direct_cost_expense',0,25)])
        for kind,amount,prior,cap in [('tax',101,100,200),('tax',0,0,200),('direct_cost',10,0,0)]:
            with self.assertRaises(ValueError):recovery_lines(kind,amount,prior,cap)
    def test_repeated_reversals_and_restoration_projection(self):
        for reversed_,restored,reversed_restored,net in [(0,0,0,200000),(100000,0,0,100000),(100000,60000,0,160000),(200000,60000,20000,40000),(200000,100000,60000,40000)]:
            self.assertEqual(commission_totals(700000,200000,reversed_,restored,reversed_restored,0,0)['commission_net_kobo'],net)
        self.assertTrue(commission_totals(700000,200000,150000,0,0,100000,50000)['commission_review_required'])
    def test_netted_receipt_is_not_positive_cash(self):
        p=receipt_partition(900000,0,900000,900000)
        self.assertEqual(p['positive_bank_backed_gross_kobo'],0)
        self.assertEqual(p['nonpositive_or_netted_gross_kobo'],900000)
        with self.assertRaises(ValueError):receipt_partition(900000,900000,100000)

class SharedADS02Gate(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,1,1,12,tzinfo=timezone.utc)
        self.user=SimpleNamespace(is_active=True,email_verified=True,is_staff=False,is_superuser=False,pk=1)
        self.access={'paid_access':False,'features':{'connect':True}}
        self.privacy=Mock(return_value=True);self.active=Mock(return_value=False);self.focus=Mock();self.focus.objects.filter.return_value.exists.return_value=False
        self.decision=Mock(return_value=self.access)
        self.privacy_module=ModuleType('accounts.group_f_r75');self.privacy_module.privacy_ready=self.privacy
        self.active_module=ModuleType('accounts.assessment_guard_r147');self.active_module.active=self.active
        self.enforcement_module=ModuleType('accounts.remote_enforcement_m11_r36');self.enforcement_module.fresh_content_state=self.decision
        self.modules=patch.dict(sys.modules,{'accounts.group_f_r75':self.privacy_module,'accounts.assessment_guard_r147':self.active_module,'accounts.remote_enforcement_m11_r36':self.enforcement_module});self.modules.start();self.addCleanup(self.modules.stop)
        self.gate=source_function('backend/accounts/campaign_delivery_r65.py','placement_context_allowed',{'__name__':'accounts.campaign_delivery_r65','__package__':'accounts','FEATURE':{'campus_life':'connect'},'decisions':self.decision,'GrowthFocusM03':self.focus,'timezone':SimpleNamespace(now=lambda:self.now),'timedelta':timedelta,'ZoneInfo':ZoneInfo,'DatabaseError':RuntimeError,'ObjectDoesNotExist':LookupError})
    def test_free_paid_sponsored_lifetime_share_same_paid_access_gate(self):
        self.assertTrue(self.gate(self.user,'campus_life',self.now))
        for tier in ('paid','sponsored','lifetime'):
            self.decision.return_value={**self.access,'paid_access':True,'tier':tier}
            self.assertFalse(self.gate(self.user,'campus_life',self.now))
    def test_focus_assessment_privacy_feature_and_database_failure(self):
        self.active.return_value=True;self.assertFalse(self.gate(self.user,'campus_life',self.now));self.active.return_value=False
        self.focus.objects.filter.return_value.exists.return_value=True;self.assertFalse(self.gate(self.user,'campus_life',self.now));self.focus.objects.filter.return_value.exists.return_value=False
        self.privacy.return_value=False;self.assertFalse(self.gate(self.user,'campus_life',self.now));self.privacy.return_value=True
        self.decision.return_value={'paid_access':False,'features':{}};self.assertFalse(self.gate(self.user,'campus_life',self.now))
        self.decision.side_effect=RuntimeError('db unavailable');self.assertFalse(self.gate(self.user,'campus_life',self.now))
    def test_ineligible_account_and_unknown_placement(self):
        self.assertFalse(self.gate(self.user,'unknown',self.now))
        for field,value in [('is_active',False),('email_verified',False),('is_staff',True),('is_superuser',True)]:
            u=SimpleNamespace(**(vars(self.user)|{field:value}));self.assertFalse(self.gate(u,'campus_life',self.now))
        self.decision.assert_not_called()

if __name__=='__main__':unittest.main(verbosity=2)
