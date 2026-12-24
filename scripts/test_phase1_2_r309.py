import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class R309Contracts(unittest.TestCase):
 def text(self,p):return (ROOT/p).read_text()
 def test_worked_route_stays_inside_authorized_local_turn(self):
  for path,parse in [('backend/accounts/static/accounts/chat_ui_r161.js','adapter.resolve(q,'),('mobile/lib/screens/campus_ai_r161.dart','LogicalRouteM50A.resolve(q,')]:
   t=self.text(path);self.assertIn(parse,t);self.assertIn("kind==='reasoning'" if path.endswith('.js') else "step['kind']=='reasoning'",t)
  browser=self.text('backend/accounts/static/accounts/chat_ui_r161.js');x=browser[browser.index('async function tryLocalM50A'):browser.index('async function send(n,generative)')];self.assertLess(x.index('result.local_authorized!==true'),x.index('await persist(v.append'));self.assertNotIn("request({action:'local_turn',question:q",x)
 def test_review_only_planner_keeps_recall_and_planner_witnesses(self):
  s=self.text('backend/accounts/static/accounts/chat_ui_r161.js');x=s[s.index('async function tryLocalM50A'):s.index('async function send(n,generative)')];self.assertIn('if(recallPassword){const a=await readRecall()',x);self.assertIn('planner.revisionPriorities(planContext,a,opened.data,+at,rv)',x);self.assertIn('planner.reviewCoverage(preview,s.minutes)',x);self.assertIn('if(recallWitness){const latest=await readRecall()',x);self.assertIn('latest.witness!==planContext.witness',x);self.assertIn('No plan has been saved.',x)
  t=self.text('mobile/lib/screens/campus_ai_r161.dart');self.assertIn('AcademicAutopilotM02.reviewCoverage(preview,step[\'minutes\'] as int)',t);self.assertIn('Open Academic Planner to review and confirm changes.',t)
 def test_native_parameterized_simulation_keeps_existing_gate(self):
  s=self.text('mobile/lib/services/academic_visual_m40a.dart');self.assertLess(s.index("if(!plus)return"),s.index("if(kind=='simulate')"));self.assertIn("build('plot: ${_boundPlot(body)}',plus:true)",s);self.assertIn('AcademicNumericR211.answer',s)
if __name__=='__main__':unittest.main()
