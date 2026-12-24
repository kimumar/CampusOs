import json,unittest
from pathlib import Path
from cwic.academic_compute_r188 import parse_premise_question,explain_premise_question,compare_evidence_hypotheses
ROOT=Path(__file__).resolve().parents[1]
class PhaseOne(unittest.TestCase):
 def test_shared_vectors(self):
  for v in json.loads((ROOT/'scripts/fixtures/m52b_r306.json').read_text()):
   with self.subTest(q=v['q']):self.assertEqual(explain_premise_question(v['q'])['status'],v['status'])
 def test_missing(self):
  r=explain_premise_question('Given a; if a and b then c; does c follow?');self.assertEqual(r['missing_direct_premises'],['b']);self.assertIn('Missing direct premises: b',r['message'])
 def test_hypothesis(self):
  r=explain_premise_question('Given a; if a then b; assume not a; compare b follow?');self.assertEqual((r['baseline']['status'],r['hypothetical']['status']),('supported','unknown'));self.assertIn('Hypothetical assumptions',r['message'])
 def test_conflict(self):self.assertIn('No clean conclusion',explain_premise_question('Given a and not a; does b follow?')['message'])
 def test_hypothesis_evidence(self):
  r=compare_evidence_hypotheses(['hot','!low','hot'],[{'id':'b','predictions':['low','hot','noise']},{'id':'a','predictions':['hot']}]);self.assertEqual(r['hypotheses'][1],{'id':'b','matched':['hot'],'opposed':['low'],'unknown':['noise']});self.assertIn('not_causal',r['interpretation'])
 def test_inconsistent_observations(self):self.assertEqual(compare_evidence_hypotheses(['a','!a'],[{'id':'h','predictions':['a']}])['status'],'conflict')
 def test_bounds(self):
  for obs,h in [(['a']*65,[{'id':'h','predictions':['a']}]),([],[]),([], [{'id':'h','predictions':['a','!a']}]),([], [{'id':'h','predictions':['a','a']}]),([], [{'id':'h','predictions':['a']},{'id':'h','predictions':['b']}])]:self.assertEqual(compare_evidence_hypotheses(obs,h)['status'],'unsupported')
 def test_no_freeform_inference(self):self.assertIsNone(parse_premise_question('Does the economy grow next year?'))
 def test_consumer_authorization_static(self):
  web=(ROOT/'backend/accounts/static/accounts/chat_ui_r161.js').read_text();native=(ROOT/'mobile/lib/screens/campus_ai_r161.dart').read_text();server=(ROOT/'backend/cwic/chat_service_r161.py').read_text();w=web[web.index('async function tryLocalM50A'):];d=native[native.index('Future<bool> _tryLocalM50A'):];self.assertLess(w.index("request({action:'local_turn'}"),w.index("else if(s.kind==='reasoning'){"));self.assertLess(d.index('spendCoreOffline'),d.index("else if(step['kind']=='reasoning'){"));self.assertIn("set(data) not in ({'action'},{'action','live'},{'action','knowledge_digest'})",server);self.assertLess(w.index('result.local_authorized!==true'),w.index("else if(s.kind==='reasoning'){"));self.assertLess(d.index("r['local_authorized']!=true"),d.index("else if(step['kind']=='reasoning'){"));self.assertIn("else answer=s.text;",w);self.assertIn("else{answer=step['text']",d)
if __name__=='__main__':unittest.main()
