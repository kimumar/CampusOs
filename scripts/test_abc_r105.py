"""Portable pure rules and static wiring tests; ORM and Flutter not certified."""
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from accounts import brain_sync_rules_r105 as b, league_rules_r105 as l
ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,10,tzinfo=timezone.utc)
class Brain(unittest.TestCase):
    def graph(self,*edges):return {'links':[{'from':a,'to':z,'confirmed':True} for a,z in edges]}
    def test_graph_normalized(self):
        self.assertEqual(b.validate('brain_links',self.graph(('b','c'),('a','b')),NOW),self.graph(('a','b'),('b','c')))
    def test_invalid_graph(self):
        for edges in [(('a','a'),),(('a','b'),('a','b')),(('a','b'),('b','c'),('c','a'))]:
            with self.assertRaises(ValueError):b.validate('brain_links',self.graph(*edges),NOW)
    def test_private_fields_rejected(self):
        for slot,value in [('brain_links',{'links':[],'notes':'private'}),('brain_horizon_settings_r91',{'overrides':{},'pdf':'private'}),('brain_interventions_r90',{'entries':[{'notes':'private'}]}),('recall_session',{})]:
            with self.assertRaises(ValueError):b.validate(slot,value,NOW)
    def test_availability_bounds(self):
        slot='brain_horizon_settings_r91'
        self.assertEqual(b.validate(slot,{'overrides':{'2026-12-11':0,'2026-12-12':240}},NOW),{'overrides':{'2026-12-11':0,'2026-12-12':240}})
        for day,m in [('2026-12-11',241),('2026-12-11',1),('2026-12-11',True),('2026-12-31',60)]:
            with self.assertRaises(ValueError):b.validate(slot,{'overrides':{day:m}},NOW)
    def trial(self):return dict(id='a',course_id='c',minutes=25,created_at=(NOW-timedelta(days=3)).isoformat(),status='pending',baseline_minutes=50,baseline_days=2)
    def test_intervention_pending_and_observed(self):
        row=self.trial();slot='brain_interventions_r90'
        self.assertEqual(b.validate(slot,{'entries':[row]},NOW),{'entries':[row]})
        ended={**row,'status':'helpful','feedback_at':NOW.isoformat(),'observed_minutes':60,'observation_complete':True}
        self.assertEqual(b.validate(slot,{'entries':[ended]},NOW),{'entries':[ended]})
        with self.assertRaises(ValueError):b.validate(slot,{'entries':[row,{**row,'id':'b'}]},NOW)
        with self.assertRaises(ValueError):b.validate(slot,{'entries':[{**ended,'observed_minutes':0}]},NOW)
    def test_intervention_time_rejection(self):
        row={**self.trial(),'created_at':(NOW+timedelta(days=1)).isoformat()}
        with self.assertRaises(ValueError):b.validate('brain_interventions_r90',{'entries':[row]},NOW)
    def test_replay_conflict_clear(self):
        a=self.graph(('a','b'));z=self.graph()
        self.assertEqual(b.decision(0,None,0,None,a),'write')
        self.assertEqual(b.decision(4,a,0,None,a),'accepted')
        self.assertEqual(b.decision(4,a,0,None,z),'conflict')
        self.assertEqual(b.decision(4,a,4,'0'*64,z),'conflict')
        self.assertEqual(b.decision(4,a,4,b.digest(a),z),'write')
        self.assertEqual(b.decision(5,z,4,b.digest(a),a),'conflict')
class League(unittest.TestCase):
    universities={'1':'One','2':'Two','3':'Three'}
    def rnd(self,c,m,*scores):return {'campaign':c,'maximum':m,'cancelled':False,'board':[{'group':u,'numerator':n,'denominator':d} for u,n,d in scores]}
    def test_equal_normalized_round_weight_and_absent(self):
        out=l.table(self.universities,[self.rnd('a',100,('1',100,1),('2',150,2)),self.rnd('b',40,('2',40,1))])['table']
        self.assertEqual([(r['university'],r['score_bp']) for r in out],[('2',8750),('1',5000),('3',0)])
        self.assertTrue(out[0]['champion'])
    def test_ties_and_cancelled(self):
        out=l.table(self.universities,[self.rnd('a',100,('1',50,1),('2',100,2)),{'campaign':'b','cancelled':True,'board':[]}])
        self.assertEqual(out['cancelled_rounds'],1)
        self.assertEqual([r['rank'] for r in out['table']],[1,1,3])
        self.assertEqual([r['champion'] for r in out['table']],[True,True,False])
    def test_no_winner_zero_or_cancelled(self):
        for rounds in [[],[{'campaign':'c','cancelled':True,'board':[]}],[self.rnd('a',10,('1',0,1))]]:
            self.assertFalse(any(r['champion'] for r in l.table(self.universities,rounds)['table']))
    def test_reject_bad_rounds(self):
        for rounds in [[self.rnd('a',100,('9',100,1))],[self.rnd('a',100,('1',101,1))],[self.rnd('a',100,('1',-1,1))],[self.rnd('a',100,('1',1,1)),self.rnd('a',100)],[{'campaign':'a','cancelled':True,'board':[{}]}]]:
            with self.assertRaises(ValueError):l.table(self.universities,rounds)
    def test_policy_scope(self):
        self.assertEqual(l.policy('League','weekly',['a'],[2,1])['universities'],[1,2])
        for rounds,ids in [(['a','a'],[1,2]),(['a'],[1,1]),(['a'],[1]),(['a'],[True,2])]:
            with self.assertRaises(ValueError):l.policy('League','weekly',rounds,ids)
    def test_owner_approval_and_no_money(self):
        s=(ROOT/'backend/accounts/league_r105.py').read_text()
        self.assertIn('d.checked_final(cid)',s);self.assertIn('source_evidence(evidence)',s);self.assertIn('Final season results are immutable',s)
        self.assertNotIn('transfer(',s);self.assertNotIn('authorize_award(',s)
class Wiring(unittest.TestCase):
    def test_sync_and_privacy_boundaries(self):
        for path,token in [('backend/accounts/urls.py','academic/brain-sync/'),('backend/accounts/brain_sync_r105.py','select_for_update()'),('backend/cwic/privacy_export055.py',"filter(kind='brain_state')"),('mobile/lib/screens/brain_sync_r105.dart','replaceIfCurrent'),('backend/cwic/retention_inventory_m08.py','unlinked_identity_reference')]:
            self.assertIn(token,(ROOT/path).read_text())
    def test_league_routes_and_scoring(self):
        for path,token in [('backend/config/urls.py','control/university-league/'),('backend/accounts/urls.py','campus/university-league/'),('backend/accounts/group_d_r70.py','University is outside this championship season'),('mobile/lib/services/auth_api.dart','campus/university-league')]:
            self.assertIn(token,(ROOT/path).read_text())
