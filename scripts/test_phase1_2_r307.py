import unittest
from cwic.academic_compute_r188 import compare_explicit_samples as samples,compare_explicit_analogy as analogy,compare_explicit_options as options,compare_evidence_hypotheses as hypotheses
class Comparisons(unittest.TestCase):
 def test_exact_sample(self):
  self.assertEqual(samples([2,4,6],[3,5])['higher'],'equal');self.assertEqual(samples([1,2],[1])['difference_numerator'],1);self.assertEqual(samples([-5,4],[0])['higher'],'second')
 def test_bounds(self):
  for x in ([],[1]*13,[1.5],[1000001],[True],None):self.assertEqual(samples(x,[0])['status'],'unsupported')
 def test_analogy(self):
  x=analogy([['a','b'],['b','c']],[['y','x'],['y','z']],[['a','x'],['b','y'],['c','z']]);self.assertEqual(x['matched'],[['y','z']]);self.assertEqual(x['unmatched'],[['x','y']]);self.assertEqual(x['extra'],[['y','x']])
 def test_invalid_analogy(self):
  for m in ([],[['a','x'],['b','x']],[['a','x']],[['a','x'],['b','y'],['c','z']]):self.assertEqual(analogy([['a','b']],[['x','y']],m)['status'],'unsupported')
 def test_same_symbols(self):self.assertEqual(analogy([['a','b']],[['a','b']],[['a','a'],['b','b']])['matched'],[['a','b']])
 def test_constraints(self):
  x=options({'alpha':[8,3],'beta':[7,4]},[2,1],[0,4]);self.assertEqual(x['best'],['beta']);self.assertFalse(x['options'][0]['eligible']);self.assertEqual(x['options'][0]['failed_criteria'],[2])
 def test_ties_and_exclusion(self):
  self.assertEqual(options({'a':[2],'b':[2]},[1],[0])['best'],['a','b']);self.assertEqual(options({'a':[2],'b':[2]},[1],[3])['best'],[])
 def test_invalid_options(self):
  for w in ([0],[-1],[101],[True],[]):self.assertEqual(options({'a':[2],'b':[2]},w,[0])['status'],'unsupported')
 def test_observations(self):
  r=hypotheses(['hot','!low'],[{'id':'heat','predictions':['hot','noise']},{'id':'cold','predictions':['low']}]);self.assertEqual(r['hypotheses'][0]['opposed'],['low']);self.assertEqual(r['hypotheses'][1]['unknown'],['noise']);self.assertEqual(hypotheses(['hot','!hot'],[{'id':'h','predictions':['hot']}])['status'],'conflict')
if __name__=='__main__':unittest.main()
