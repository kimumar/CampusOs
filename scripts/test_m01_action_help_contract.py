import unittest,ast
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class ActionHelpTests(unittest.TestCase):
    def function(self,file,name):
        text=(ROOT/file).read_text();tree=ast.parse(text)
        return ast.get_source_segment(text,next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name))
    def test_mutations_recheck_fresh_account(self):
        circle=self.function('backend/cwic/collaboration.py','get_circle')
        self.assertIn('select_for_update()',circle);self.assertIn("permits_feature_content(current,'circles'",circle)
        file='backend/cwic/community052.py'
        for wrapper,handler,gate,write,final in [
            ('join_invite','join_invite_data',"permits_feature_content(locked,'circles'",'CircleMembership.objects.get_or_create',"if not access(request,'circles')"),
            ('applications','application_data',"permits_feature_content(locked,'opportunities'",'OpportunityApplication.objects.update_or_create','if not opportunity_access(request)')]:
            with self.subTest(name=wrapper):
                self.assertIn('return '+handler+'(request)',self.function(file,wrapper))
                text=self.function(file,handler);self.assertIn('with transaction.atomic()',text)
                self.assertLess(text.index('select_for_update()'),text.index(gate));self.assertLess(text.index(gate),text.index(write));self.assertGreater(text.rindex(final),text.index(write));self.assertIn('transaction.set_rollback(True)',text)
        gigs=self.function('backend/campus_gigs/application055k.py','application');self.assertLess(gigs.index('select_for_update()'),gigs.index('premium_eligible(user)'));self.assertIn('transaction.set_rollback(True)',gigs)
        policy=self.function('backend/accounts/remote_enforcement_m11_r36.py','permits_feature_content');self.assertIn('allowed(user,feature,now)',policy);self.assertIn('pending_required(user,feature_legal_keys(feature))',policy)
        fresh=self.function('backend/accounts/remote_enforcement_m11_r36.py','fresh_content_state');self.assertIn('StudentUser.objects.filter(pk=user.pk, is_active=True, email_verified=True)',fresh);self.assertIn('feature_allowed(state, feature, ACADEMIC_SWITCHES)',fresh)
    def test_dialog_help_titles(self):
        for file,features in [('lecture_timetable_screen.dart',['Lecture Timetable'])]:
            text=(ROOT/'mobile/lib/screens'/file).read_text();
            for title in features:self.assertIn("FeatureHelpM01(feature: '"+title+"'",text)
        profile=(ROOT/'mobile/lib/screens/profile_screen.dart').read_text()
        for title in ('Profile','Refer & Earn','Change password','Log out','Gentle reminders','Campus Pulse privacy'):
            self.assertNotIn("FeatureHelpM01(feature: '"+title+"'",profile)
    def test_validation_rehearses_disposable_source_copy(self):
        text=(ROOT/'scripts/Install-CampusWalk-05611B.ps1').read_text();self.assertIn("'--target-root',$TargetRoot",text)
        self.assertIn('OfflineTransaction(clone,',self.function('scripts/rehearse_m01_migration.py','disposable_transaction_rehearsal'))
