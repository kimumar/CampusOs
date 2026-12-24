import unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]
class R310Contracts(unittest.TestCase):
 def test_existing_source_guards(self):
  js=(R/'backend/accounts/static/accounts/chat_ui_r161.js').read_text();d=(R/'mobile/lib/screens/campus_ai_r161.dart').read_text();self.assertIn('documentStep={query:s.topic',js);self.assertIn('await retrieveMemory(n,documentStep)',js);self.assertIn('answerMode:mode',d);self.assertIn('courseWitness',d)
 def test_existing_recall_guards(self):
  js=(R/'backend/accounts/static/accounts/chat_ui_r161.js').read_text();d=(R/'mobile/lib/screens/campus_ai_r161.dart').read_text();self.assertIn('s.intervention?adapter.revisionAdvice(rows)',js);self.assertIn('if(recallWitness){const latest=await readRecall()',js);self.assertIn("step['intervention']==true?LogicalRouteM50A.revisionAdvice(list)",d);self.assertIn('witnesses.add(()=>jsonEncode(rows())==stamp)',d)
 def test_visual_and_cache_guards(self):
  for p in ['backend/accounts/static/accounts/academic_visual_m40a.js','mobile/lib/services/academic_visual_m40a.dart']:
   s=(R/p).read_text();self.assertLess(s.index('if(!plus)'),s.index("if(kind==='hierarchy')" if p.endswith('.js') else "if(kind=='hierarchy')"));self.assertIn('Supplied hierarchy',s)
  self.assertIn('_exactOffset', (R/'mobile/lib/services/study_reuse_m35b.dart').read_text())
if __name__=='__main__':unittest.main()
