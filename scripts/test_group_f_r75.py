import copy, hashlib, json, sys, unittest
from pathlib import Path
from datetime import datetime, timezone
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.group_f_rules_r75 import CHECKS,envelope,legal_ready
from group_f_acceptance_r75 import source_blockers

class GroupF75(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,9,tzinfo=timezone.utc);self.candidate='a'*64
        self.data={'schema':1,'candidate_manifest_sha256':self.candidate,'scope':'commercial_production','source_complete':True,'reviewer':'synthetic reviewer','reviewed_at':self.now.isoformat(),'checks':{k:{'passed':True,'sha256':hashlib.sha256(k.encode()).hexdigest(),'artifact':k+'.json'} for k in CHECKS}}
    def test_valid_envelope(self):self.assertTrue(envelope(self.data,self.candidate,now=self.now))
    def test_exact_candidate(self):
        with self.assertRaises(ValueError):envelope(self.data,'b'*64,now=self.now)
    def test_reject_incomplete_or_duplicate(self):
        for change in ('missing','false','duplicate','future','local','unclosed','unsafe'):
            d=copy.deepcopy(self.data);a,b=CHECKS[:2]
            if change=='missing':del d['checks'][a]
            if change=='false':d['checks'][a]['passed']=1
            if change=='duplicate':d['checks'][a]['sha256']=d['checks'][b]['sha256']
            if change=='future':d['reviewed_at']='2027-01-01T00:00:00+00:00'
            if change=='local':d['scope']='local'
            if change=='unclosed':d['source_complete']=False
            if change=='unsafe':d['checks'][a]['artifact']='../x.json'
            with self.subTest(change=change),self.assertRaises(ValueError):envelope(d,self.candidate,now=self.now)
    def test_latest_legal_terms(self):
        self.assertTrue(legal_ready({'terms':1,'privacy':2},{1,2,3}))
        for required,accepted in [({},set()),({'terms':1},{1}),({'terms':1,'privacy':2},{1,3}),({'terms':True,'privacy':2},{1,2})]:self.assertFalse(legal_ready(required,accepted))
    def test_integration_boundaries(self):
        for module in ('campaign_checkout_r66','group_d_r70','recruitment_delivery_r74','employer_publication_r74','campaigns_r64'):
            self.assertIn('activation_ready()', (ROOT/'backend/accounts'/f'{module}.py').read_text())
        for module in ('campaign_delivery_r65','recruitment_delivery_r74','group_d_r70','campaign_checkout_r66'):
            self.assertIn('privacy_ready(', (ROOT/'backend/accounts'/f'{module}.py').read_text())
        self.assertIn('group_c_source_complete',source_blockers(ROOT))
        self.assertIn('cwic_event_kind_time',(ROOT/'backend/cwic/models.py').read_text())
        self.assertIn('Subquery(newest)',(ROOT/'backend/accounts/campaigns_r64.py').read_text())
    def test_migrations_inventory_exact(self):
        base=json.loads((ROOT/'BASELINE_SOURCE_SHA256.json').read_text());plan=json.loads((ROOT/'baseline/R56_INCREMENTAL_MIGRATION_PLAN.json').read_text())
        actual=sorted(p.parts[-3]+'.'+p.stem for p in ROOT.glob('backend/*/migrations/[0-9]*.py') if p.relative_to(ROOT).as_posix() not in base)
        self.assertEqual(actual,sorted(plan['expected_new_migrations']))
