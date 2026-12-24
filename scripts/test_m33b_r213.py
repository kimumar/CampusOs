"""Portable source contracts; executable browser and native fixtures are separate."""
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class LocalMemoryContract(unittest.TestCase):
 def read(self,p):return (ROOT/p).read_text()
 def test_migration_verifies_reopened_copy_before_delete(self):
  s=self.read('mobile/lib/services/lesson_notes_storage.dart');m=s[s.index('static Future<Box<dynamic>> migrate'):s.index('static Future<Box<dynamic>> _encrypted')];self.assertLess(m.index('replacement.flush()'),m.index('replacement.close()'));self.assertLess(m.index('Hive.openBox<dynamic>'),m.index('legacy.deleteFromDisk()'));self.assertIn('sameValue(reopened.get(k),legacy.get(k))',m);self.assertIn('if(await Hive.boxExists(newName))throw StateError',s);self.assertIn('HiveAesCipher(key)',s)
 def test_existing_backup_alias_and_deletion_witness(self):
  s=self.read('mobile/lib/services/manual_backup051.dart');self.assertEqual(s.count('LessonNotesStorage.openForBackup()'),2);self.assertIn('LessonNotesStorage.checkGrowth(box,owner,key,next)',s);self.assertIn('LessonNotesStorage.hidden(owner',s);d=self.read('mobile/lib/services/lesson_notes_storage.dart');self.assertIn('await _witness!.put(marker,true);await _witness!.flush()',d);self.assertIn('!hidden(AccountScope.id',d);self.assertIn('Complete interrupted explicit deletions',d)
 def test_local_recall_no_network_upload_or_automatic_chat_append(self):
  s=self.read('mobile/lib/screens/campus_ai_r161.dart');m=s[s.index('Future<void> _recallMemory'):s.index('Future<String?> _localAnswer')];self.assertIn('AuthApi.requireProtectedStudyAccess()',m);self.assertIn('v.requireCurrent',m);self.assertIn('ChatHistoryR161.recall',m);self.assertNotIn('campusAiChatR161',m);self.assertNotIn('ChatHistoryR161.append',m);self.assertIn('memoryRevision',m)
  js=self.read('backend/accounts/static/accounts/chat_ui_r161.js');m=js[js.index("async function retrieveMemory(n)"):js.index("if($('memory-form'))")];self.assertIn('v.recall(snapshot,info.account',m);self.assertIn('localStorage.getItem(noteKey)!==noteRaw',m);self.assertNotIn('request(',m);self.assertNotIn('persist(',m);self.assertIn('textContent=([...reviewed,...rows.slice(0,5-reviewed.length)]',m);self.assertNotIn("method:'POST'",m)
 def test_material_library_reuses_storage_and_only_text_for_recall(self):
  s=self.read('mobile/lib/services/lesson_notes_storage.dart');m=s[s.index('static List<Map<String,dynamic>> materialExcerpts'):s.index('// Backup retains')];self.assertIn("k.startsWith('$owner::')",m);self.assertIn('PrivateRecoveryR123.check(owner,generation)',m);self.assertNotIn("row['bytes']",m);self.assertIn('materialMaxCount',m);self.assertIn('readyMaterial',m);self.assertIn('AcademicDocumentIndexR214.search',m);self.assertIn('LessonNotesStorage.openMaterials()',self.read('mobile/lib/screens/shared_materials034e.dart'))
 def test_caps_and_existing_local_only_notes(self):
  s=self.read('mobile/lib/services/lesson_notes_storage.dart');self.assertIn('maxNotes = 500, maxBytes = 8*1024*1024, maxText = 30000',s);self.assertIn('newSize>oldSize',s);self.assertIn('count>=maxNotes',s);self.assertIn('if(results.length>=5)',self.read('mobile/lib/services/chat_vault_r161.dart'));self.assertIn('Local notes storage limit reached',s)
if __name__=='__main__':unittest.main()
