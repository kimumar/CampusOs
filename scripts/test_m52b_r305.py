import json,unittest
from pathlib import Path
from cwic.academic_compute_r188 import compose_premises as compose,compare_premise_scenarios as compare
FIX=Path(__file__).parent/'fixtures'/'m52b_premises_r305.json'
class PremiseTests(unittest.TestCase):
 def test_domain_vectors(self):
  for v in json.loads(FIX.read_text()):
   with self.subTest(v=v['name']):
    r=compose(v['facts'],v['rules'],v['query']);self.assertEqual(r['status'],v['status']);self.assertEqual(r['query_support'],v['support']);self.assertEqual(r['conflicts'],v.get('conflicts',[]));self.assertEqual(r['missing_direct_premises'],v.get('missing',[]));self.assertEqual([x['literal'] for x in r['trace']],v['trace'])
 def test_hypothesis_recomputed(self):
  r=compare(['funding'],[{'id':'r','if':['funding'],'then':'project'}],'project',['!funding']);self.assertEqual(r['baseline']['status'],'supported');self.assertEqual(r['hypothetical']['status'],'unknown');self.assertTrue(r['changed']);self.assertIn('not_causal_proof',r['interpretation'])
 def test_hypothesis_not_fact(self):
  r=compose([], [{'id':'r','if':['a'],'then':'b'}],'b',assumptions=['a']);self.assertEqual(r['trace'][0]['kind'],'assumption');self.assertEqual(r['status'],'supported')
 def test_reverse_implication_not_inferred(self):
  self.assertEqual(compose(['b'],[{'id':'r','if':['a'],'then':'b'}],'a')['status'],'unknown')
 def test_no_explosion(self):
  r=compose(['a','!a'],[],'z');self.assertEqual(r['status'],'conflict');self.assertEqual(r['query_support'],'unknown');self.assertEqual(r['trace'],[])
 def test_cycle_without_seed(self):
  self.assertEqual(compose([], [{'id':'r','if':['a'],'then':'b'},{'id':'s','if':['b'],'then':'a'}],'a')['status'],'unknown')
 def test_cycle_seed_trace(self):
  r=compose(['a'],[{'id':'r','if':['a'],'then':'b'},{'id':'s','if':['b'],'then':'a'}],'b');self.assertEqual([x['literal'] for x in r['trace']],['a','b'])
 def test_order_independence(self):
  rules=[{'id':'z','if':['a'],'then':'b'},{'id':'a','if':['b'],'then':'c'}];self.assertEqual(compose(['a','a'],rules,'c'),compose(['a'],rules[::-1],'c'))
 def test_bad_inputs(self):
  for facts,rules,q,assumptions in [(['a\n'],[],'a',[]),([1],[],'a',[]),([],[],'a', ['a','!a']),([],[],'a',['a','a']),([], [{'id':'r','if':[],'then':'a'}],'a',[]),([], [{'id':'r','if':['a'],'then':'b','x':1}],'b',[]),([], [{'id':'r','if':['a'],'then':'b'},{'id':'r','if':['b'],'then':'c'}],'b',[]),([],[],'__import__',[]),(['a']*65,[],'a',[]),([],[],'a',['a']*17),([], [{'id':'r','if':['a']*9,'then':'b'}],'b',[])]:
   with self.subTest(q=q,rules=rules):self.assertEqual(compose(facts,rules,q,assumptions=assumptions)['status'],'unsupported')
 def test_long_chain(self):
  rules=[{'id':f'r{i:02}','if':[f'a{i}'],'then':f'a{i+1}'} for i in range(64)];r=compose(['a0'],rules,'a64');self.assertEqual(r['status'],'supported');self.assertEqual(len(r['trace']),65)
 def test_atom_bound(self):
  rules=[{'id':f'r{i}','if':[f'a{i}',f'b{i}'],'then':f'c{i}'} for i in range(64)];self.assertEqual(compose([],rules,'x')['status'],'unsupported')
if __name__=='__main__':unittest.main()
