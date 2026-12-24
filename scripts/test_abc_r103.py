"""R103 executable pure-rule tests and source wiring (not native integration)."""
import unittest
from datetime import datetime, timezone
from pathlib import Path
from accounts.campaign_finance_rules_r65 import balances, project
from accounts.championship_rules_r101 import attempt_mapping,private_presentation,canonical_answers,score,validate_mapping
from accounts.academic_sync_rules_r98 import validate_batch
from cwic.policy import balanced_posting
ROOT=Path(__file__).resolve().parents[1]
Q=[{'id':'q1','prompt':'A question','options':['A','B','C','D'],'correct':1,'points':10}]
NOW=datetime(2026,12,10,tzinfo=timezone.utc)

class DirectResidual(unittest.TestCase):
    def test_partial_direct_return_then_recognition_and_earned_refund(self):
        ops=[('receive',1000,''),('refund',250,'fee'),('recognize',450,''),('refund',100,'fee'),('prize',300,'')]
        for _,lines in project(1000,300,ops):balanced_posting(lines)
        b=balances(1000,300,ops);self.assertEqual((b['deferred'],b['net_revenue'],b['earned_refund']),(0,350,100))
    def test_provider_return_then_recognition(self):
        ops=[('provider_receive',1000,25),('provider_refund',350,200),('recognize',500,''),('prize',150,'')]
        b=balances(1000,300,ops);self.assertEqual((b['deferred'],b['net_revenue'],b['net_contribution']),(0,500,475))
    def test_inexact_unfunded_duplicate_recognition(self):
        for ops in ([('receive',1000,''),('refund',250,'fee'),('recognize',700,'')],[('receive',999,''),('recognize',700,'')],[('receive',1000,''),('refund',700,'fee'),('recognize',1,'')],[('receive',1000,''),('recognize',700,''),('recognize',1,'')]):
            with self.assertRaises(ValueError):balances(1000,300,ops)
    def test_reconciliation_consumers(self):
        code=(ROOT/'backend/accounts/campaign_finance_r65.py').read_text()
        self.assertIn('remaining_fee(',code);self.assertIn('Duplicate historical winner settlement',code);self.assertIn("JournalEntry.objects.prefetch_related('lines').in_bulk",code)

class AttemptTokens(unittest.TestCase):
    def test_independent_attempts_and_legacy_compatibility(self):
        a,b=attempt_mapping(Q),attempt_mapping(Q)
        av=private_presentation(Q,'a',a)[0];bv=private_presentation(Q,'b',b)[0]
        self.assertNotEqual(av['id'],bv['id']);self.assertNotIn('correct',av)
        good={av['id']:next(o['id'] for o in av['options'] if o['text']=='B')}
        self.assertEqual(score(Q,canonical_answers(Q,good,a)),10)
        self.assertEqual(canonical_answers(Q,{'q1':1},None),{'q1':1})
        for mapping in (b,None):
            with self.assertRaises(ValueError):canonical_answers(Q,good,mapping)
        self.assertEqual(private_presentation(Q,'a',a)[0],av)
    def test_reject_malformed_or_invalid_answers(self):
        a=attempt_mapping(Q);token=a['q1']['id']
        for ans in ({token:True},{token:0},{'q1':1},[]):
            with self.assertRaises(ValueError):canonical_answers(Q,ans,a)
        with self.assertRaises(ValueError):validate_mapping(Q,{'q1':{'id':token,'options':[1,1,2,3]}})
    def test_privacy_and_manual_contract(self):
        code=(ROOT/'backend/accounts/championship_r101.py').read_text()
        self.assertIn('rules.canonical_answers',code);self.assertNotIn('transfer(',code)
        export=(ROOT/'backend/cwic/privacy_export055.py').read_text();self.assertNotIn("'transport_map'",export)

class SyncChronology(unittest.TestCase):
    def row(self,**kwargs):
        payload=dict(id='t',title='Exam',kind='exam',created_at='2026-12-09T00:00:00Z',updated_at='2026-12-10T00:00:00Z',due_at='2026-12-15T00:00:00Z',done=True,completed_at='2026-12-09T12:00:00Z')
        return dict(kind='task',id='t',expected_revision=0,expected_digest=None,deleted=False,payload={**payload,**kwargs})
    def test_valid_and_bad_dates(self):
        self.assertEqual(len(validate_batch([self.row()],NOW)),1)
        for row in (self.row(created_at='2026-12-11T00:00:00Z'),self.row(completed_at='2026-12-08T00:00:00Z'),self.row(completed_at='2026-12-11T00:00:00Z'),{**self.row(),'kind':[]}):
            with self.assertRaises(ValueError):validate_batch([row],NOW)
    def test_auto_plan_is_explicit_and_local(self):
        source=(ROOT/'mobile/lib/services/academic_horizon_r103.dart').read_text()
        self.assertIn("raw['enabled']!=true",source);self.assertIn('hasUnlimitedAcademicUsage',source);self.assertIn('replaceIfCurrent',source)
        self.assertNotIn('CloudSync',source);self.assertNotIn('AcademicQuotaM24.use',source)
        self.assertIn('AcademicHorizonR103.request(generation)',(ROOT/'mobile/lib/services/academic_change056.dart').read_text())
