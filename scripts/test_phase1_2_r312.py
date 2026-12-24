import unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]
class R312Contracts(unittest.TestCase):
 def test_classification_uses_existing_authorization_and_no_persistence(self):
  js=(R/'backend/accounts/static/accounts/chat_ui_r161.js').read_text();d=(R/'mobile/lib/screens/campus_ai_r161.dart').read_text()
  for fragment in ['paid&&practiceAccess&&classification','await session.verifyDocCourse()','session.current()','study:v.guided(items,true,[],classification)','!session.source&&!session.localChecked','localStorage.getItem(noteKey)!==noteRaw','check.onchange=action(']:self.assertIn(fragment,js)
  for fragment in ['online&&paid&&chosen?.error==null&&classification','guidedSourceCheck?.call()','sourceClassification:sourceClassification','!documentsCurrent()||DateTime.now().millisecondsSinceEpoch>=expiry','guidedSourceCheck==null&&!guidedLocal&&!guidedRecorded','await _guidedAction(n,(_)']:self.assertIn(fragment,d)
 def test_source_provenance_and_checklist_consumer(self):
  js=(R/'backend/accounts/static/accounts/chat_ui_r161.js').read_text();d=(R/'mobile/lib/screens/campus_ai_r161.dart').read_text()
  for text in [js,d]:
   self.assertIn('passage_sha256',text);self.assertIn('classificationReview()',text);self.assertIn('Checklist is temporary',text);self.assertIn('Not factual verification or mastery',text)
  self.assertIn('sourceRefs.get(session.classification?view.question:view.reference)',js);self.assertIn("guidedLocalSourceRefs![g.row['question']]!['text']",d);self.assertIn('LinearProgressIndicator',d)
 def test_scope_and_facet_caps(self):
  for file in ['backend/accounts/static/accounts/study_material_r143.js','mobile/lib/services/lesson_notes_storage.dart']:
   s=(R/file).read_text();self.assertIn("['arguments','evidence','limitations','applications']",s);self.assertIn("'evidence_practice'",s)
  self.assertIn('allowedCourseIds:allowedCourseIds,answerMode:f',(R/'mobile/lib/services/lesson_notes_storage.dart').read_text())
if __name__=='__main__':unittest.main()
