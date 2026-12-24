import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from test_m52a_r300 import fixture,NOW
from cwic.academic_knowledge_r300 import canonical,digest,prepare,reviewed_rows,select
from cwic.academic_knowledge_pack_r299 import admit
import json
class Evidence(unittest.TestCase):
 def setUp(self):
  self.grant,raw=fixture();self.record=json.loads(prepare(raw,self.grant,NOW))['records'][0]
 def admit(self,rows):
  p=canonical({'schema':1,'records':rows});return admit(p,{**self.grant,'sha256':digest(p)},NOW)
 def test_exact_conflicts_rejected(self):
  for summary in [self.record['summary'].upper(),self.record['summary'].replace(' ','  ')]:
   with self.assertRaises(ValueError):self.admit([self.record,{**self.record,'id':'x','summary':summary}])
 def test_distinct_revision_retained(self):
  rows=self.admit([self.record,{**self.record,'id':'x','revision':'9'}]);self.assertEqual(len(rows),2);self.assertIn('revision 9',select('Example',rows))
 def test_identical_revision_deduplicated(self):self.assertEqual(len(self.admit([self.record,{**self.record,'id':'x'}])),1)
 def test_conflict_backend(self):
  rows=self.admit([self.record]);self.assertIn('different summaries',select('Example',rows+[{**rows[0],'summary':rows[0]['summary'].upper()}]))
 def test_no_partial_source(self):
  rows=self.admit([self.record]);r={**rows[0],'summary':'x'*2000,'attribution':'a'*250,'source_url':'https://en.wikipedia.org/'+'x'*1900};self.assertIn('no partial source was shown',select('Example',[r]))
 def test_consumer_guards_preserved(self):
  root=Path(__file__).resolve().parents[1];web=(root/'backend/accounts/static/accounts/chat_ui_r161.js').read_text();native=(root/'mobile/lib/screens/campus_ai_r161.dart').read_text()
  for source in [web,native]:
   self.assertIn('Current reviewed evidence unavailable. No answer was inferred.',source);self.assertIn('knowledge_digest',source)
  self.assertIn('guardKnowledge()',web);self.assertIn('knowledgeGuard()',native)
if __name__=='__main__':unittest.main()
