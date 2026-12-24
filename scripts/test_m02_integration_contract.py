import ast, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

class M02Contracts(unittest.TestCase):
    def test_auth_route_and_gate(self):
        src=(ROOT/'backend/cwic/academic_views_m02.py').read_text()
        ast.parse(src)
        self.assertIn('@permission_classes([IsAuthenticated])',src)
        self.assertIn("fresh_content_state(user, 'exam_rescue')",src)
        self.assertIn("feature_allowed(state, feature, ACADEMIC_SWITCHES)",(ROOT/'backend/accounts/remote_enforcement_m11_r36.py').read_text())
        self.assertIn('private, no-store',src)
        self.assertIn("path('academic/exam-rescue/preview/', exam_rescue_preview)",(ROOT/'backend/accounts/urls.py').read_text())
    def test_reachable_screen_and_help(self):
        planner=(ROOT/'mobile/lib/screens/academic_planner_screen.dart').read_text()
        self.assertIn('const AcademicIntelligenceM02()',planner)
        self.assertIn('AuthApi.hasAcademicIntelligence',planner)
        screen=(ROOT/'mobile/lib/screens/academic_intelligence_m02.dart').read_text()
        self.assertIn("FeatureHelpM01(feature: ['Exam Rescue','Mistake Bank','Comeback'][section]",screen)
        self.assertNotIn("_help('",screen)
        for name in ('Exam Rescue','Replan unfinished work','Mistake Bank','Academic Comeback'):
            self.assertIn(name,screen)
    def test_account_scope_and_no_new_schema(self):
        storage=(ROOT/'mobile/lib/services/academic_m02_storage.dart').read_text()
        self.assertIn("AccountScope.key('m02::$record')",storage)
        self.assertIn('AuthApi.sessionGeneration',storage)
        self.assertIn('AuthApi.hasAcademicIntelligence',storage)
        self.assertNotIn('http.',storage)
