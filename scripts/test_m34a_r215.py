"""Focused offline/sync privacy and existing authority wiring; native not executed here."""
import unittest
from pathlib import Path
from accounts.recovery_rules056 import contains_file_payload,legacy_conflict_free
from accounts.academic_sync_rules_r98 import metadata
R=Path(__file__).resolve().parents[1]
def src(p):return (R/p).read_text()
class LocalSync(unittest.TestCase):
 def test_document_shapes_blocked_even_without_binary(self):
  for row in [{'bytes':[1,2],'pdf':True},{'original':'abc','kind':'pdf'}, {'prepared_hash':'h','text':'secret'}, {'index':{'chunks':[],'text_hash':1}},{'source_kind':'material','text':'secret'},{'documents':[]},{'document_key':'id'},{'ocr_results':'x'},{'nested':[{'IMAGE_BYTES':[1]}]},{'text':'%PDF-1.4'}]:
   with self.subTest(row=row):self.assertTrue(contains_file_payload(row))
 def test_old_independent_notes_and_recall_are_allowed(self):
  self.assertFalse(contains_file_payload({'id':'1','title':'Lecture','text':'Momentum','course_id':'PHY101','updated_at':'2026-01-01T00:00:00Z'}))
  self.assertFalse(contains_file_payload({'session_id':'1','notes':'notes','current_index':0,'questions':[{'question':'Q','index':1}],'answers':{'0':'A'}}))
  self.assertFalse(legacy_conflict_free(True,{'deleted':True},False,{'id':'x'}))
 def test_cloud_boundary_reuses_guard_on_write_and_reads(self):
  s=src('backend/accounts/cloud_views.py');self.assertIn('contains_file_payload as _contains_file_payload',s);self.assertLess(s.index('if _contains_file_payload(payload)'),s.index('validated.append'));self.assertEqual(s.count('if any(_contains_file_payload'),2)
 def test_opt_in_at_entry_and_after_await(self):
  p=src('mobile/lib/services/profile_storage.dart');self.assertIn('return raw is int && raw >= 0 ? raw : 0;',p);self.assertIn("'$owner::progress_sync_consent_r215'",p);self.assertIn('previous+1',p)
  c=src('mobile/lib/services/cloud_sync.dart');self.assertIn('AuthApi.onlineSessionVerified && ProfileStorage.progressSyncConsentR215(owner).isOdd',c)
  d=src('mobile/lib/services/progress_delta_r96.dart');body=d[d.index('static Future<void> sync('):d.index('/// Full snapshot')];self.assertIn('if(!consent.isOdd||!AuthApi.onlineSessionVerified||resolving)return;',body);self.assertIn('ProfileStorage.progressSyncConsentR215(owner)!=consent',body);self.assertIn('await AuthApi.progressWriteR96(batch);\n      check();',body);self.assertIn('check();if(resolving)return;',body);self.assertIn('await _persist(owner,epoch,saved);check();',body)
  self.assertIn('Previously shared counts remain available for explicit review or removal',src('mobile/lib/screens/profile_screen.dart'))
 def test_conflict_visibility_and_explicit_recovery(self):
  h=src('mobile/lib/screens/home_screen.dart');self.assertIn('valueListenable:ProgressDeltaR96.conflictChanges',h);self.assertIn('CloudSync.progressConflict?',h)
  p=src('mobile/lib/screens/profile_screen.dart');body=p[p.index('Future<void> _syncNow()'):p.index('Future<void> _withdrawReferralEarnings')];self.assertIn('await CloudSync.recoverLegacyRecords()',body);self.assertNotIn('CloudSync.synchronize()',body)
 def test_existing_tombstone_before_delete_and_scope(self):
  s=src('mobile/lib/services/lesson_notes_storage.dart');d=s[s.index('static Future<void> deleteMaterial'):s.index('static bool readyMaterial')];self.assertLess(d.index('await witness.flush()'),d.index('await box.delete(key)'));self.assertIn('witness.containsKey(materialDeletionKey(k)))await box.delete(k)',s);self.assertIn('!materialVisible(k)',s);self.assertIn('!materialVisible(key)',s);self.assertIn('!=expectedRevision',s)
  self.assertIn('LessonNotesStorage.materialVisible(key)',src('mobile/lib/screens/shared_materials034e.dart'))
 def test_no_material_backup_or_sync_route(self):
  b=src('mobile/lib/services/manual_backup051.dart');boxes=b[b.index('static const boxes'):b.index('static const _aad')];self.assertNotIn('materials',boxes);self.assertNotIn('campus_metadata_sync',boxes);self.assertIn("names.intersection({'documents','document_key','document_index','prepared_hash'",b)
  xml=src('mobile/android/app/src/main/res/xml/campus_walk_data_extraction_rules.xml');self.assertIn('<cloud-backup>',xml);self.assertIn('<device-transfer>',xml);self.assertEqual(xml.count('<exclude domain="root" path="."'),2)
  self.assertIn('android:allowBackup="false"',src('mobile/android/app/src/main/AndroidManifest.xml'))
  s=src('mobile/lib/services/academic_metadata_sync_r98.dart');self.assertIn("{'course','lecture','task'}",s);self.assertNotIn('openMaterials',s)
 def test_existing_offline_authority_and_local_consumers(self):
  a=src('mobile/lib/services/auth_api.dart');s=a[a.index('static Future<void> requireProtectedStudyAccess'):a.index('static bool get onlineAcademicTools')];self.assertIn('if(onlineSessionVerified)',s);self.assertIn('if(_protectedStudyBlocked)throw',s)
  c=src('mobile/lib/screens/campus_ai_r161.dart');body=c[c.index('Future<void> _recallMemory'):c.index('Future<String?> _localAnswer')];self.assertIn('LessonNotesStorage.materialExcerpts',body);self.assertNotIn('campusAiChatR161(',body);self.assertNotIn('generate',body)
  self.assertIn('localSourceCurrent',src('mobile/lib/screens/recall_practice_screen.dart'));self.assertIn('if(use==true&&sourceCurrent())',src('mobile/lib/screens/shared_materials034e.dart'))
 def test_browser_backup_and_generation_separation(self):
  b=src('backend/accounts/static/accounts/study_material_r143.js');self.assertIn('const target=vault||candidate',b);self.assertIn('if(dead.has(n.id))continue',b);self.assertIn('if((incoming.documents||[]).length)fail',b);self.assertEqual(b.count('root.fetch('),1)
if __name__=='__main__':unittest.main()
