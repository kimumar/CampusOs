"""M36C portable routing/consumer checks; Dart assertions are source wiring only."""
import unittest
from pathlib import Path
from cwic.chat_router_r161 import route
from cwic.assistant_contract_r136 import Authority
from scripts.test_m24c_r161 import Turn as BaseTurn
ROOT=Path(__file__).resolve().parents[1]
class ConsumerTurns(BaseTurn):
 def test_existing_plan_consumers_no_generation(self):
  self.auth=Authority('u','1',frozenset({'guidance','study','academic_coach','exam_rescue','planner','recall','smart_notes'}))
  for q,mode in [('daily missions','mission'),('automatic catch-up','catch_up'),('study tomorrow for 120 minutes','tomorrow'),('exam rescue','rescue'),('autopilot','autopilot')]:
   with self.subTest(q=q):
    self.reserve.reset_mock();self.read.reset_mock();r=self.ask(q);self.assertEqual(r['destination'],mode);self.assertFalse(r['generated']);self.reserve.assert_called_once();self.g.run_paid.assert_not_called()
 def test_shared_document_and_recall_routes(self):
  self.auth=Authority('u','1',frozenset({'guidance','study','smart_notes','recall'}))
  self.assertEqual(self.ask('open my documents')['destination'],'notes')
  for q,kind in [('find energy in my documents','notes_find'),('find energy in my smart notes','notes_find'),('recall energy from my study history','recall_find')]:
   self.reserve.reset_mock();self.read.reset_mock();r=self.ask(q);self.assertEqual(r['local_action'],{'kind':kind,'query':'energy'});self.assertFalse(r['generated']);self.reserve.assert_called_once();self.read.assert_not_called();self.g.run_paid.assert_not_called()
 def test_revoked_document_feature_and_other_account(self):
  self.auth=Authority('u','1',frozenset({'guidance','study'}))
  for q in ['find energy in my documents','find energy in another student notes']:
   r=self.ask(q);self.assertNotIn('local_action',r);self.g.run_paid.assert_not_called()
class Wiring(unittest.TestCase):
 def read(self,p):return (ROOT/p).read_text()
 def test_indirect_plan_consumer_shared_picker(self):
  for f in ['home_screen','academic_coach_m02','academic_intelligence_m02']:
   self.assertIn('FocusStudyScreen(',self.read('mobile/lib/screens/'+f+'.dart'))
  for f in ['focus_study_screen','smart_notes_screen']:
   s=self.read('mobile/lib/screens/'+f+'.dart');self.assertIn('SharedMaterials034e(pickText:true,courseId:course)',s);self.assertIn('DocumentImportHelpM36C',s);self.assertIn('DocumentTextExtractor.appendReviewedText',s)
 def test_current_source_checks(self):
  s=self.read('mobile/lib/screens/shared_materials034e.dart');self.assertIn('sourceCurrent',s);self.assertIn('currentMaterial',s);self.assertIn('materialUsage',s);self.assertIn('onDuplicate:',s)
  s=self.read('mobile/lib/services/study_mission_storage.dart');self.assertIn('saved.where(_visibleMission)',s);self.assertIn('selection.where(_visibleMission)',s)
 def test_no_file_in_external_link(self):
  s=self.read('mobile/lib/widgets/document_import_help_m36c.dart');self.assertIn('https://worklife-tools.online/',s);self.assertIn('launchUrl',s);self.assertNotIn('File(',s);self.assertNotIn('http.post',s)
  s=self.read('backend/accounts/templates/accounts/study_material_r143.html');self.assertIn('href="https://worklife-tools.online/"',s)
del BaseTurn
