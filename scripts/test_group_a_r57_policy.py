"""Pure policy regression tests independent of Django or Flutter availability."""
import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from accounts.closure_rules_r40 import feature_allowed
from accounts.remote_enforcement_rules_r36 import ACADEMIC_SWITCHES, community_creation, route_feature, required_legal_keys, rights_action

class GroupAPolicyR57(unittest.TestCase):
    def test_maintenance_and_scoped_switches_never_grant_entitlement(self):
        state={'features':{'account':True,'academics':True,'connect':True,'connect_integration':True,'gigs':False},'remote_disabled_features':[]}
        self.assertTrue(feature_allowed(state,'questions',ACADEMIC_SWITCHES))
        self.assertFalse(feature_allowed(state,'gigs',ACADEMIC_SWITCHES))
        self.assertFalse(feature_allowed({**state,'remote_disabled_features':['questions']},'questions',ACADEMIC_SWITCHES))
        self.assertTrue(feature_allowed({**state,'remote_disabled_features':['questions']},'exam_rescue',ACADEMIC_SWITCHES))
        for key in ('questions','challenges','connect_integration'):
            self.assertFalse(feature_allowed({**state,'remote_disabled_features':['academics']},key,ACADEMIC_SWITCHES))
            self.assertFalse(feature_allowed({**state,'maintenance_mode':True},key,ACADEMIC_SWITCHES))
        self.assertTrue(feature_allowed({**state,'maintenance_mode':True},'account',ACADEMIC_SWITCHES))
        self.assertFalse(feature_allowed({'features':{}},'questions',ACADEMIC_SWITCHES))
    def test_community_pause_does_not_stop_completion_or_safety_actions(self):
        base='/api/v1/cwic/circles/1/'
        self.assertTrue(community_creation(base+'posts/','POST'))
        self.assertTrue(community_creation(base+'mentorship/','POST',{'action':'request'}))
        self.assertFalse(community_creation(base+'mentorship/','POST',{'action':'withdraw'}))
        self.assertTrue(community_creation(base+'mentorship/2/milestones/','POST',{'title':'Fixture'}))
        self.assertFalse(community_creation(base+'mentorship/2/milestones/','POST',{'id':1,'completed':True}))
        for path in (base+'posts/2/report/',base+'posts/2/block/',base+'sessions/2/complete/',base+'membership/'):
            self.assertFalse(community_creation(path,'POST'))
    def test_route_legal_and_account_recovery_boundaries(self):
        self.assertEqual(route_feature('/api/v1/cwic/connect/1/import-preview/'),'connect_integration')
        for route in ('/api/v1/auth/logout/','/api/v1/auth/academic-records/','/api/v1/auth/policies/','/api/v1/auth/commerce/play/verify/','/api/v1/cwic/privacy/export/'):
            self.assertIsNone(route_feature(route));self.assertFalse(required_legal_keys(route))

    def test_rights_routes_are_explicit_and_method_scoped(self):
        report='/api/v1/gigs/jobs/4/report/'
        self.assertTrue(rights_action(report,'POST'))
        self.assertFalse(rights_action(report,'GET'))
        self.assertFalse(rights_action('/api/v1/gigs/jobs/4/arbitrary/report/','POST'))
        self.assertEqual(route_feature('/api/v1/gigs/jobs/4/arbitrary/report/'),'gigs')
        for p in ('saved','application'):
            path=f'/api/v1/gigs/jobs/4/{p}/'
            self.assertTrue(rights_action(path,'DELETE'))
            self.assertFalse(rights_action(path,'POST'))
            self.assertEqual(route_feature(path),'gigs')
        self.assertTrue(rights_action('/api/v1/cwic/circles/4/membership/','DELETE'))
        self.assertFalse(rights_action('/api/v1/cwic/circles/4/membership/','POST'))
        self.assertTrue(rights_action('/api/v1/auth/growth/goals/','POST',{'action':'consent','opted_in':False}))
        self.assertFalse(rights_action('/api/v1/auth/growth/goals/','POST',{'action':'consent','opted_in':True}))

    def test_mobile_secondary_and_indirect_consumer_contract(self):
        root=Path(__file__).resolve().parents[1]
        def read(p):return (root/p).read_text(encoding='utf-8')
        for screen,feature in {'recall_practice_screen':'recall','application_readiness046':'gigs','gigs_tracker055l':'gigs','circle_focus054':'circles','server_growth_m03_screen':'challenges','connect_import055':'connect_integration','shared_materials034e':'smart_notes'}.items():
            self.assertIn(f"RemoteFeatureGateR36(feature:'{feature}'",read(f'mobile/lib/screens/{screen}.dart'))
        self.assertIn('rows.where(canSee)',read('mobile/lib/screens/local_inbox053_screen.dart'))
        self.assertIn('remoteAccessFingerprint',read('mobile/lib/main.dart'))
        self.assertIn('remotePolicyChanges.addListener(_policyChanged)',read('mobile/lib/main.dart'))
        self.assertIn("remoteFeatureEnabled('exam_rescue')",read('mobile/lib/services/academic_recovery_m08.dart'))
