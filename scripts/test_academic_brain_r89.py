"""Static wiring and safety contracts; Flutter behavior is in mobile/test."""
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
def read(path):return (ROOT/path).read_text()
class BrainWiring(unittest.TestCase):
 def test_shared_memory_consumers(self):
  for file in ['mobile/lib/services/study_mission_storage.dart','mobile/lib/screens/academic_coach_m02.dart','mobile/lib/screens/academic_report_screen.dart']:
   self.assertIn('AcademicBrainR89.memory(',read(file))
 def test_existing_guards_and_quota(self):
  coach=read('mobile/lib/screens/academic_coach_m02.dart'); part=coach.split('Future<void> _generateHorizon()',1)[1].split('Widget _horizonPanel',1)[0]
  self.assertIn('_check()',part);self.assertIn("AcademicQuotaM24.use('autopilot')",part);self.assertLess(part.index("next['scheduled_minutes']==0"),part.index("AcademicQuotaM24.use('autopilot')"))
  self.assertNotIn('hasUnlimitedAcademicUsage)throw',part)
  self.assertIn("await AcademicQuotaM24.use(assessmentMode",coach)
 def test_private_graph_and_no_external_ai(self):
  brain=read('mobile/lib/services/academic_brain_r89.dart');coach=read('mobile/lib/screens/academic_coach_m02.dart')
  self.assertEqual(coach.count("AcademicM02Storage.replaceIfCurrent('brain_links',fresh"),2)
  self.assertIn("validatedLinks(allNodes,next)",coach)
  self.assertIn("row['confirmed']!=true",brain);self.assertIn('reachable(to,from)',brain)
  for token in ['http://','https://','AuthApi','Hive','dart:io']:
   self.assertNotIn(token,brain)
 def test_preview_not_completion_or_notification(self):
  coach=read('mobile/lib/screens/academic_coach_m02.dart');part=coach.split('Future<void> _generateHorizon()',1)[1].split('Widget _horizonPanel',1)[0]
  self.assertNotIn('AcademicNotifications',part);self.assertNotIn('coach_plan',part);self.assertIn('horizonPreview=next',part)
