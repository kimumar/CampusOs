"""Focused portable wiring and privacy contracts; native execution separately registered."""
import unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]
class DocumentsContract(unittest.TestCase):
 def s(self,p):return (R/p).read_text()
 def test_shared_library(self):
  s=self.s('mobile/lib/screens/shared_materials034e.dart');self.assertIn('LessonNotesStorage.openMaterials()',s);self.assertIn('LessonNotesStorage.materialExcerpts',s);self.assertIn('LessonNotesStorage.currentMaterial',s);self.assertNotIn('http.post',s);self.assertIn('SharedMaterials034e()',self.s('mobile/lib/screens/worklife_tools_screen056.dart'))
 def test_default_private_and_revision(self):
  s=self.s('mobile/lib/services/lesson_notes_storage.dart');self.assertIn("'academic':false",s);self.assertIn("row['revision']!=revision",s);self.assertIn("next.remove('text');next.remove('pages');next.remove('prepared_hash')",s);self.assertIn('AcademicDocumentIndexR214.search',s);self.assertIn('PrivateRecoveryR123.check(owner,generation)',s)
 def test_help_both_platforms(self):
  for p in ('mobile/lib/screens/shared_materials034e.dart','backend/accounts/templates/accounts/study_material_r143.html'):
   s=self.s(p);self.assertIn('Academic documents uploaded here can be used by Campus AI and Smart Recall to serve you better, personalize your learning and help you prepare for tests and examinations.',s);self.assertIn('Your original documents remain on your device. Advanced AI assistance may use relevant extracted passages only with your permission.',s)
 def test_local_recall_and_no_network_content(self):
  s=self.s('backend/accounts/static/accounts/revision_document_r214.js');self.assertIn('documentExcerpts',s);self.assertIn('localStorage.getItem(store)!==raw',s);self.assertNotIn("method:'POST'",s);self.assertIn('cw-private-invalidated',s);self.assertIn('localSourceCurrent',self.s('mobile/lib/screens/recall_practice_screen.dart'))
 def test_backup_exclusion(self):
  s=self.s('backend/accounts/static/accounts/study_material_r143.js');self.assertIn('function notesOnly(v){return {version:1,scope:v.scope,notes:v.notes,',s);self.assertIn('deleted_notes:v.deleted_notes',s);self.assertIn('restoreNotes',s)
 def test_limits_and_index(self):
  s=self.s('mobile/lib/services/academic_document_index_r214.dart');self.assertIn('maxText = 30000, maxPages = 30',s);self.assertIn('maxChunks = 100',s);self.assertIn('checksum',s);self.assertIn('text.substring(clipStart,clipEnd)',s)
if __name__=='__main__':unittest.main()
