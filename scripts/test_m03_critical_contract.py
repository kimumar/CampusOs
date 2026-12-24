import ast, unittest, sys, types
from unittest.mock import Mock, patch
from datetime import datetime, timezone

def extract(path, names, env):
    tree=ast.parse(read(path));tree.body=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names];exec(compile(tree,path,"exec"),env);return env
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(p):return (ROOT/p).read_text(encoding='utf-8')
class CriticalContractsM03(unittest.TestCase):
    def test_authenticated_fresh_account_scope(self):
        s=read('backend/accounts/growth_server_m03.py');ast.parse(s)
        self.assertIn('@permission_classes([IsAuthenticated])',s);self.assertIn("allowed(user,'account',now)",s)
        self.assertIn('select_for_update().filter(pk=request.user.pk)',s);self.assertIn('filter(pk=pk,user=user)',s)
        self.assertIn('private, no-store',s)
    def test_focus_constraints_and_server_clock(self):
        s=read('backend/accounts/growth_server_m03.py');self.assertIn('focus_credit(row.started_at,now',s)
        self.assertNotIn("request.data.get('minutes')",s)
        self.assertIn('m03_one_open_focus',read('backend/accounts/migrations/0030_m03_server_growth.py'))
    def test_consent_and_no_external_marketing(self):
        s=read('backend/accounts/growth_server_m03.py');self.assertIn('opted_in=True,next_review_at__lte=now',s)
        self.assertIn("'external_messages_sent':0",s)
        self.assertIn('student_retention_in_app_review',read('backend/cwic/autopilot052.py'))
        self.assertNotIn('send_mail',s);self.assertNotIn('paid_until',s)
    def test_screen_access_and_guidance(self):
        self.assertIn('ServerGrowthM03Screen',read('mobile/lib/screens/growth_m03_screen.dart'))
        self.assertIn('serverGrowthM03',read('mobile/lib/services/auth_api.dart'))
        s=read('mobile/lib/screens/server_growth_m03_screen.dart')
        self.assertIn("feature: 'Online study goals access'",s)
        self.assertEqual(s.count('FeatureHelpM01('),1)
    def test_replan_records_linked_timed_blocks(self):
        s=read('mobile/lib/screens/academic_intelligence_m02.dart');self.assertIn('FocusStudyScreen(missionId:id',s)
        self.assertIn('remainingTopics(plan,{...done,...timedDone},timedMinutes:AcademicM02Rules.timedRescueMinutes',s)
        self.assertIn('auto_attempt_day',s)
        self.assertIn('m02-rescue::$planKey::',read('mobile/lib/services/academic_m02_rules.dart'))
    def test_migration_and_installer_gates(self):
        self.assertIn('0030_m03_server_growth',read('scripts/rehearse_m01_migration.py'))
        self.assertIn('Live migration and installation are not authorized',read('scripts/Install-CampusWalk-05611B.ps1'))
    def test_campaign_attribution_separate_from_referral(self):
        s=read('backend/accounts/growth_campaigns_m03.py');ast.parse(s)
        self.assertIn('Fresh owner MFA required.',s)
        authority=read('backend/cwic/rep_authority_r178.py');self.assertIn('PublishingGrant.objects.filter',authority);self.assertIn("e.payload.get('operation')!='authorize'",authority)
        rules=extract('backend/cwic/rep_rules_r178.py',{'eligible_grants'},{})['eligible_grants']
        membership=Mock();membership.objects.filter.return_value.exists.return_value=True
        reviewed=Mock();a=types.ModuleType('cwic.rep_authority_r178');a.reviewed_roles=reviewed
        b=types.ModuleType('cwic.rep_rules_r178');b.eligible_grants=rules
        c=types.SimpleNamespace(promoter_id=42,promoter=types.SimpleNamespace(is_active=True,email_verified=True,is_staff=False),unit_id=7,level='100',role='representative');now=datetime.now(timezone.utc)
        eligible=extract('backend/accounts/growth_campaigns_m03.py',{'eligible'},{'AcademicMembership':membership})['eligible']
        with patch.dict(sys.modules,{'cwic.rep_authority_r178':a,'cwic.rep_rules_r178':b}):
            for rows,expected in [([(1,42,'principal')],True),([(1,99,'principal'),(2,42,'delegate')],True),([],False),([(1,42,'delegate')],False),([(1,42,'principal'),(2,42,'delegate')],False),([(1,99,'principal')],False),([(1,99,'principal'),(2,42,'delegate'),(3,43,'delegate'),(4,44,'delegate')],False)]:
                reviewed.return_value=rows;self.assertEqual(eligible(c,now),expected)
            reviewed.assert_called_with(7,'100',now);membership.objects.filter.assert_called_with(user_id=42,verified=True,unit_id=7,level='100')
            membership.objects.filter.return_value.exists.return_value=False;self.assertFalse(eligible(c,now))
        self.assertIn('filter(pk=pk,promoter=user)',s);self.assertIn("state='active',accepted_at__isnull=False",s)
        self.assertNotIn('StudentReferralAttribution.objects',s);self.assertNotIn('SubscriptionPayment.objects',s)
        self.assertIn('attribute_campaign(request,user)',read('backend/accounts/web_portal.py'))
        self.assertIn('0031_m03_growth_campaigns',read('scripts/rehearse_m01_migration.py'))
        self.assertIn('cw_owner_growth_campaigns_m03',read('backend/accounts/owner_navigation056.py'))
    def test_item_level_revision_and_mission_integration(self):
        s=read('mobile/lib/services/revision_m02.dart');self.assertIn("mock:${AcademicRetentionR99.identity(r)}",s);self.assertIn("jsonEncode([row['course_id'],row['question_id']])",read('mobile/lib/services/academic_retention_r99.dart'))
        self.assertIn('includeMaintenance',s);self.assertIn('reviewed_at',s)
        s=read('mobile/lib/services/study_mission_storage.dart');self.assertIn('Scheduled review:',s);self.assertIn('timedRescueBlocks',s)

    def test_live_new_checkout_gate_preserves_reconciliation(self):
        s=read('backend/accounts/paystack_service.py');ast.parse(s)
        self.assertIn('CW_PAYSTACK_LIVE_CHECKOUT',s)
        self.assertIn('not settings.DEBUG and all',s)
        self.assertIn("if not checkout_configured() or not allows('paystack'):",s)
        cfg=types.SimpleNamespace(PAYSTACK_SECRET_KEY='sk_live_fixture',DEBUG=False,CW_PAYSTACK_LIVE_CHECKOUT=True,CW_TRUST_REQUIRED=True,CW_OWNER_MFA_REQUIRED=True,CW_SUBSCRIPTION_PROVIDER_ONLY=True,CWIC_CANDIDATE_ENABLED=True)
        call=Mock(return_value={'authorization_url':'https://checkout.paystack.com/fixture'});allowed=Mock(return_value=True)
        a=types.ModuleType('accounts.payment_control_r176');a.allows=allowed
        b=types.ModuleType('accounts.provider_rules056');b.checkout_url=lambda u:u=='https://checkout.paystack.com/fixture'
        e=extract('backend/accounts/paystack_service.py',{'PaystackUnavailable','checkout_configured','initialize','verify'},{'settings':cfg,'_call':call,'__package__':'accounts'})
        with patch.dict(sys.modules,{'accounts.payment_control_r176':a,'accounts.provider_rules056':b}):
            self.assertEqual(e['initialize']('fixture@example.test',70000,'fixture','https://example.test/callback'),'https://checkout.paystack.com/fixture')
            for flag in ('CW_PAYSTACK_LIVE_CHECKOUT','CW_TRUST_REQUIRED','CW_OWNER_MFA_REQUIRED','CW_SUBSCRIPTION_PROVIDER_ONLY','CWIC_CANDIDATE_ENABLED'):
                setattr(cfg,flag,False);call.reset_mock()
                with self.assertRaises(e['PaystackUnavailable']):e['initialize']('fixture@example.test',70000,'fixture','https://example.test/callback')
                call.assert_not_called();e['verify']('fixture/ref');call.assert_called_once_with('GET','/transaction/verify/fixture%2Fref');setattr(cfg,flag,True)
            allowed.return_value=False;call.reset_mock()
            with self.assertRaises(e['PaystackUnavailable']):e['initialize']('fixture@example.test',70000,'fixture','https://example.test/callback')
            call.assert_not_called();e['verify']('fixture');call.assert_called_once_with('GET','/transaction/verify/fixture')
        self.assertIn('def verify(reference):',s)
        self.assertIn('CW_PAYSTACK_LIVE_CHECKOUT = os.environ.get("CW_PAYSTACK_LIVE_CHECKOUT","0")',read('backend/config/settings.py'))
