from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
def read(path):return (ROOT/path).read_text(encoding='utf-8')
class M03Contracts(unittest.TestCase):
    def test_question_access_and_no_key_before_score(self):
        s=read('backend/accounts/question_catalogue_m02.py');self.assertIn("allowed(user,'questions')",s);self.assertIn('member__verified=True',s);self.assertIn("state='published'",s);self.assertIn('course__unit__university_id',s)
        import ast
        fn=next(n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name=='public');public=ast.get_source_segment(s,fn);self.assertNotIn('correct_index',public);self.assertNotIn('permission_evidence',public)
    def test_owner_review_audit_and_revocation(self):
        s=read('backend/accounts/question_catalogue_m02.py');self.assertIn('Fresh owner MFA required.',s);self.assertIn('Event.objects.create',s);self.assertIn("q.state='revoked'",s);self.assertIn("q.state!='draft'",s)
    def test_catalogue_and_compact_evidence(self):
        s=read('mobile/lib/screens/academic_coach_m02.dart');self.assertIn('InstitutionalQuestionsM02',s)
        r=read('mobile/lib/services/revision_m02.dart');self.assertIn('institutional:$id',r);self.assertIn('shared_attempts',r)
        self.assertIn('RevisionM02.attempts',read('mobile/lib/screens/academic_report_screen.dart'))
        self.assertIn('RevisionM02.dueTopics',read('mobile/lib/services/study_mission_storage.dart'))
    def test_challenge_no_cash_and_account_boundary(self):
        s=read('mobile/lib/services/growth_m03.dart');self.assertIn('AuthApi.hasUsableAccess',s);self.assertIn("AccountScope.key('m03::challenges')",s)
        self.assertIn('No cash or Plus grant is issued',read('mobile/lib/screens/growth_m03_screen.dart'))
    def test_migration_rehearsal_and_navigation(self):
        self.assertIn('0029_m02_institutional_questions',read('scripts/rehearse_m01_migration.py'))
        self.assertIn('cw_owner_questions_m02',read('backend/accounts/owner_navigation056.py'))
        self.assertIn('GrowthM03Screen',read('mobile/lib/screens/home_screen.dart'))
        self.assertIn('m02_comeback',read('mobile/lib/services/study_mission_storage.dart'))
    def test_multi_exam_queue(self):
        s=read('mobile/lib/screens/academic_intelligence_m02.dart');self.assertIn('queuedTopics',s);self.assertIn('local_exam_id',s);self.assertIn('A queued exam has changed',s)
