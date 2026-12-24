import unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]
class RecoveryWorkflowContract(unittest.TestCase):
 def test_native_review_scope(self):
  s=(R/'mobile/lib/screens/campus_ai_r161.dart').read_text();self.assertIn('AcademicContextM36A.select(\'review my academic recovery for $code\'',s);self.assertIn('initialCourseId:id,initialTab:view,confirmAssistantPlan:true',s);self.assertIn('selection.courses.length!=1',s)
 def test_web_preview_requires_scope_and_explicit_confirmation(self):
  s=(R/'backend/accounts/static/accounts/planning_ui_r156.js').read_text();self.assertIn('if(scopeMissing)throw Error',s);self.assertIn("!scopeMissing&&!$('course').value",s);self.assertIn('Other saved course blocks are retained',s)
 def test_native_plan_revalidates(self):
  s=(R/'mobile/lib/screens/academic_coach_m02.dart').read_text();self.assertIn('Selected course is no longer available',s);self.assertIn('This course-specific plan replaces the currently saved coach plan only if you confirm',s);self.assertIn('validateReview();await AcademicQuotaM24.use',s)
if __name__=='__main__':unittest.main()
