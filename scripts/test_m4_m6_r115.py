import ast
from datetime import datetime, timedelta, timezone
from pathlib import Path
import unittest
from cwic.worker_outcomes_r115 import REGISTERED, named_outcome
from cwic.worker_recovery_rules_r111 import classify_receipt
from accounts.infra_evidence_rules_r115 import evidence_state
from campus_gigs.career_scale_r80 import bounded_passes
ROOT=Path(__file__).resolve().parents[1]

class M4M6(unittest.TestCase):
    def test_all_configured_handlers_have_contract(self):
        tree=ast.parse((ROOT/'backend/cwic/autopilot052.py').read_text())
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='tasks')
        names=set()
        for n in ast.walk(fn):
            if isinstance(n,ast.Assign) and isinstance(n.value,ast.Dict) and any(isinstance(t,ast.Name) and t.id=='items' for t in n.targets):
                names.update(k.value for k in n.value.keys)
            if isinstance(n,ast.Subscript) and isinstance(n.value,ast.Name) and n.value.id=='items':
                if isinstance(n.slice,ast.Constant):names.add(n.slice.value)
                elif isinstance(n.slice,ast.IfExp):names.update((n.slice.body.value,n.slice.orelse.value))
        self.assertTrue(names)
        self.assertEqual(names,REGISTERED)
    def test_unknown_shape_and_handler(self):
        for data in (None, [], {'made_up':5}):self.assertEqual(named_outcome('finance',data),'partial')
        self.assertEqual(named_outcome('not_registered',{'done':5}),'partial')
    def test_typed_outcomes(self):
        self.assertEqual(named_outcome('operational_event_aggregation',{'done':3,'failed':0}),'success')
        self.assertEqual(named_outcome('operational_event_aggregation',{'done':0,'failed':0}),'idle')
        self.assertEqual(named_outcome('operational_event_aggregation',{'done':True}),'partial')
        self.assertEqual(named_outcome('operational_event_aggregation',{'done':2,'nested':{'failed':1}}),'partial')
    def test_provider_statuses(self):
        self.assertEqual(named_outcome('provider_checkout_reconciliation',{'checked':2,'outcomes':{'verified':2}}),'success')
        self.assertEqual(named_outcome('provider_checkout_reconciliation',{'checked':2,'outcomes':{'verified':1,'new_unknown':1}}),'partial')
        self.assertEqual(named_outcome('provider_checkout_reconciliation',{'checked':2,'outcomes':{'verified':1}}),'partial')
    def test_discovery_partial_flags(self):
        result=bounded_passes(lambda:{'checked':1,'status':'partial','deferred_budget':True},critical=True,max_passes=2)
        self.assertEqual(result['checked'],2);self.assertEqual(result['status'],'partial');self.assertTrue(result['deferred_budget'])
    def test_deferral(self):
        self.assertEqual(named_outcome('opportunity_discovery',{'processed':1,'deferred_budget':True}),'deferred')
    def test_receipt_digest_and_status(self):
        compact,digest,status=classify_receipt({'done':2,'failed':1},'operational_event_aggregation')
        self.assertEqual(status,'partial');self.assertEqual(len(digest),64)
    def test_evidence_expiry_and_warning(self):
        now=datetime(2026,12,10,12,tzinfo=timezone.utc)
        for hours,state in ((0,'current'),(17,'current'),(18,'refresh_due'),(24,'refresh_due'),(25,'expired'),(-1,'expired')):
            self.assertEqual(evidence_state(now-timedelta(hours=hours),now,valid=True),state)
        self.assertEqual(evidence_state(now,now,valid=False),'missing_or_invalid')
        self.assertEqual(evidence_state(None,now,valid=True),'missing_or_invalid')
    def test_monitor_never_reissues_evidence(self):
        s=(ROOT/'backend/accounts/infra_evidence_review_r115.py').read_text()
        for bad in ('.save(','.update(','.create(','observe_budget(','observe_provider('):self.assertNotIn(bad,s)
        self.assertIn('current_budget(now)',s)
    def test_optimization_source_contract(self):
        s=(ROOT/'backend/cwic/operations_intelligence056.py').read_text()
        self.assertIn("KeyTextTransform('handler','details')",s)
        self.assertIn(".defer('summary')",s)
        self.assertIn('Subquery(control)',s)
