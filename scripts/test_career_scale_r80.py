"""Portable R80 queue/scaling tests; no database or live network acceptance."""
import unittest,sys
from pathlib import Path
from urllib.parse import urlsplit
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from campus_gigs.career_scale_r80 import fair_sources,bounded_passes,priority_region
from campus_gigs.career_targets_r80 import BOARD_LEADS
from cwic.opportunity_targets_m04 import TARGETS,STATES,targeted_r80
from cwic.opportunity_semantics056 import deadlines
class R80(unittest.TestCase):
 def test_fair_rotation(self):
    rows=[('a',i) for i in range(1000)]+[('b',1),('c',2)]
    actual=list(fair_sources(rows,lambda x:x[0],lambda k:{'a':9,'b':0,'c':1}[k]));self.assertEqual(actual[:4],[('b',1),('c',2),('a',0),('a',1)]);self.assertCountEqual(actual,rows)
 def test_many_sources_progress(self):
    rows=[(str(i),j) for i in range(200) for j in range(20)];result=list(fair_sources(rows,lambda x:x[0],lambda k:0));self.assertEqual(len({x[0] for x in result[:200]}),200);self.assertEqual(len(result),4000)
 def test_passes_bounds_and_zero_progress(self):
    values=iter([{'checked':10,'published':4},{'checked':0,'published':0},{'checked':10}]);self.assertEqual(bounded_passes(lambda:next(values),critical=True,clock=lambda:0),{'checked':10,'published':4,'passes_r80':2})
    self.assertEqual(bounded_passes(lambda:{'checked':10},critical=True,clock=lambda:0)['checked'],30)
    self.assertEqual(bounded_passes(lambda:{'checked':10},critical=False,clock=lambda:0)['checked'],10)
 def test_time_and_stop(self):
    t=iter([0,101]);self.assertEqual(bounded_passes(lambda:{'checked':1},critical=True,clock=lambda:next(t))['passes_r80'],1)
    def stop():raise InterruptedError()
    with self.assertRaises(InterruptedError):bounded_passes(lambda:{'checked':10},critical=True,checkpoint=stop)
 def test_regions(self):
    self.assertEqual([priority_region(i,'original') for i in range(8)],['Nigeria','original','West Africa remote','original','worldwide remote','original','Africa remote','original'])
 def test_targets(self):
    self.assertGreaterEqual(len(TARGETS),50);self.assertEqual(len(TARGETS),len({x[2] for x in TARGETS}));self.assertEqual(len(STATES),37)
    for i,row in enumerate(TARGETS):self.assertEqual(targeted_r80(2*i)[1],urlsplit(row[2]).hostname)
    for i,state in enumerate(STATES):self.assertIn(state,targeted_r80(2*i+1)[0]);self.assertIsNone(targeted_r80(2*i+1)[1])
    self.assertEqual(len(BOARD_LEADS),len({x['base_url'] for x in BOARD_LEADS}));self.assertTrue(all(x['provider'] in ('lever','ashby','greenhouse','smartrecruiters','workable') for x in BOARD_LEADS))
 def test_split_deadline(self):
    expected=deadlines(['Application deadline: 15 January 2027']);actual=deadlines(['Application deadline:','15 January 2027']);self.assertEqual(expected,actual);self.assertFalse(actual[1]);self.assertEqual(len(actual[0]),1)
    self.assertTrue(deadlines(['Application deadline:','15/01/2027'])[1]);self.assertEqual(deadlines(['Unrelated event','15 January 2027']),([],False))
 def test_wiring(self):
    read=lambda p:(ROOT/p).read_text()
    recovery=read('backend/campus_gigs/recovery044.py');self.assertIn('fair_sources(x',recovery);self.assertIn('selections[sid].update',recovery);self.assertIn('request_cap-stats',recovery)
    search=read('backend/cwic/career_search_m04.py');self.assertIn('pk__gt=cursor',search);self.assertIn('per_host[host]>=20',search);self.assertIn("'approved':False",search)
    qualification=read('backend/cwic/autonomous_opportunities056.py');self.assertIn('promote(all_policies,now)',qualification);self.assertIn('live[\'digest\']!=p[\'digest\']',qualification)
    verification=read('backend/cwic/opportunity_service054.py');self.assertIn('max_passes=3',verification);self.assertIn('source_current(current.source,a.opportunity.source_url)',verification)
    self.assertIn('verify_adaptive',read('backend/cwic/autopilot052.py'))
if __name__=='__main__':unittest.main()
