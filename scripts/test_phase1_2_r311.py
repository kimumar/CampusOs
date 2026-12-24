import unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]
class R311Contracts(unittest.TestCase):
 def test_source_practice_existing_guard_and_no_persistence(self):
  js=(R/'backend/accounts/static/accounts/chat_ui_r161.js').read_text();d=(R/'mobile/lib/screens/campus_ai_r161.dart').read_text()
  self.assertIn('guidedSession={id,plus:true,source:true,expiry:',js);self.assertIn('localStorage.getItem(noteKey)!==noteRaw',js);self.assertIn('await session.verifyDocCourse()',js);self.assertIn('!session.source&&!session.localChecked',js)
  self.assertIn('GuidedPracticeR228(sourcePracticeItems!,plus:true,sourceClassification:sourceClassification)',d);self.assertIn('!documentsCurrent()||DateTime.now().millisecondsSinceEpoch>=expiry',d);self.assertIn('guidedSourceCheck==null&&!guidedLocal&&!guidedRecorded',d);self.assertIn('guidedSourceCheck!=null||guidedLocal',d)
 def test_paired_facet_source_consumer_and_revalidation(self):
  js=(R/'backend/accounts/static/accounts/chat_ui_r161.js').read_text();d=(R/'mobile/lib/screens/campus_ai_r161.dart').read_text();store=(R/'mobile/lib/services/lesson_notes_storage.dart').read_text()
  self.assertIn('academicAnswer(academicRows,q,academicStep.answerMode)',js);self.assertIn('academicAnswer(hits,topic,mode:mode)',d);self.assertIn('allowedCourseIds:allowedCourseIds,answerMode:f',store);self.assertIn("if(answerMode!='practice')'coverage_limited':true",store)
 def test_mixed_practice_not_admitted(self):
  js=(R/'backend/accounts/static/accounts/logical_route_m50a.js').read_text();d=(R/'mobile/lib/services/logical_route_m50a.dart').read_text();self.assertIn("if(steps.some(s=>['practice','evidence_practice'].includes(s.answer_mode))",js);self.assertIn("if(steps.any((s)=>{'practice','evidence_practice'}.contains(s['answer_mode']))",d)
if __name__=='__main__':unittest.main()
