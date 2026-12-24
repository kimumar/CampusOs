"""Static source contracts only: Flutter behavioral tests live in mobile/test."""
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]

def read(name):return (ROOT/name).read_text(encoding='utf-8')

class RetentionContracts(unittest.TestCase):
    def test_screen_reachable_from_existing_navigation(self):
        self.assertIn('const AcademicCoachM02()',read('mobile/lib/screens/academic_intelligence_m02.dart'))
        self.assertIn('const AcademicCoachM02()',read('mobile/lib/screens/home_screen.dart'))
        self.assertIn('const AcademicCoachM02()',read('mobile/lib/screens/academic_report_screen.dart'))
    def test_access_and_scope(self):
        screen=read('mobile/lib/screens/academic_coach_m02.dart')
        self.assertIn('epoch==AuthApi.sessionGeneration&&AuthApi.hasAcademicIntelligence',screen)
        self.assertIn('AcademicM02Storage.requireAccess(epoch)',screen)
        self.assertIn("AcademicM02Storage.write('practice',next,epoch)",screen)
        storage=read('mobile/lib/services/academic_m02_storage.dart')
        self.assertIn("AccountScope.key('m02::$record')",storage)
        self.assertIn('requireAccess(epoch)',storage)
    def test_private_questions_require_source_permission_explanation(self):
        logic=read('mobile/lib/services/academic_autopilot_m02.dart')
        for field in ('permission_confirmed','source','explanation','correct_index','options'):
            self.assertIn("raw['"+field+"']",logic)
        self.assertIn('Use the separate online university catalogue',read('mobile/lib/screens/academic_coach_m02.dart'))
    def test_daily_mission_integration(self):
        src=read('mobile/lib/services/study_mission_storage.dart')
        for call in ('AcademicInsightsR88.topicEvidence','AcademicBrainR89.memory','AcademicAutopilotM02.carryForward','AcademicM02Rules.remainingTopics','AcademicMissionPlanner.select(candidates,max:max)'):
            self.assertIn(call,src)
        self.assertIn('if(!AuthApi.hasAcademicIntelligence)return [];',src)
        self.assertIn('bool advancedPlan=false, int max=3',src)
        self.assertIn('advancedPlan:true,max:32',read('mobile/lib/screens/academic_coach_m02.dart'));self.assertIn('.take(16)',read('mobile/lib/screens/academic_coach_m02.dart'))
        self.assertIn('epoch!=AuthApi.sessionGeneration',src)
        self.assertIn('old.where((m) => m[\'version\'] == 2 && m[\'done\'] == true)',src)
    def test_report_and_backup_integrated(self):
        report=read('mobile/lib/screens/academic_report_screen.dart');self.assertIn('AcademicBrainR89.memory(',report);self.assertIn('recall:reviews,attempts:mockAttempts',report);self.assertIn("AcademicM02Rules.maps(brain['mastery'])",report)
        self.assertIn("'campus_academic_m02_v1'",read('mobile/lib/services/manual_backup051.dart'))
    def test_help_per_new_feature(self):
        src=read('mobile/lib/screens/academic_coach_m02.dart')
        self.assertIn("FeatureHelpM01(feature: ['Academic Autopilot','Topic Mastery','Past Questions & Mocks'][tab]",src)
        for title in ('Academic Autopilot','Automatic Catch-Up','Topic Mastery Intelligence','Add authorized question','Private Past Question Bank','Mock examination','Review mock results','Saved mock attempts','Manage question bank'):
            self.assertNotIn("_help('"+title+"'",src)
        self.assertNotIn("_help('Submit mock'",src);self.assertIn('Unanswered questions count as incorrect.',src)
    def test_dart_behavioral_tests_exist(self):
        src=read('mobile/test/academic_autopilot_m02_test.dart')
        self.assertGreaterEqual(src.count("test('"),6)
