"""Mobile source-wiring assertions and executable canonical policy fixture tests.
Not Flutter or Dart runtime verification; native cases staged separately.
"""
import unittest
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime, timezone, timedelta
from cwic.subscription_rules055i import snapshot
ROOT=Path(__file__).resolve().parents[1]
def read(p):return (ROOT/p).read_text()
def mobile(p):return read('mobile/lib/'+p)
NOW=datetime(2026,12,13,tzinfo=timezone.utc)
class CanonicalCases(unittest.TestCase):
    def user(self,**kw):
        return SimpleNamespace(**({'is_authenticated':True,'is_active':True,'email_verified':True,'complimentary_lifetime':False,'paid_until':None,'google_paid_until':None,'complimentary_until':None,'ambassador_until':None,'sponsored_until':None,'trial_expires_at':None,'trial_started_at':None,'trial_duration_days':3}|kw))
    def test_four_tiers(self):
        for kw,expected in [({},False),({'paid_until':NOW+timedelta(days=1)},True),({'sponsored_until':NOW+timedelta(days=1)},True),({'complimentary_lifetime':True},True)]:
            with self.subTest(kw=kw):
                r=snapshot(self.user(**kw),NOW);self.assertEqual(r['paid_access'],expected);self.assertEqual(r['features']['gigs'],expected);self.assertEqual(r['features']['opportunities'],expected)
    def test_expiry_exclusive_even_with_active_trial(self):
        r=snapshot(self.user(paid_until=NOW,trial_expires_at=NOW+timedelta(days=1)),NOW);self.assertTrue(r['academic_access']);self.assertFalse(r['paid_access']);self.assertEqual(r['state'],'trial')
    def test_refused_account(self):
        for kw in [{'is_active':False},{'email_verified':False},{'is_authenticated':False}]:
            self.assertFalse(snapshot(self.user(complimentary_lifetime=True,**kw),NOW)['paid_access'])
class MobileWiring(unittest.TestCase):
    def test_publication_authority(self):
        a=mobile('services/auth_api.dart');self.assertIn('fingerprint!=remoteAccessFingerprint',a);self.assertIn('_requireEpoch(epoch)',a);self.assertIn('if(_signingOut',a);self.assertIn('onlineCheckDue || _accessRenewalDue',a)
        for m in ('gigs','cwic'):
            s=a.split('>> '+m+'(',1)[1].split('  static Future',1)[0]
            self.assertIn('await ensureOnline()',s);self.assertIn('_requirePublication(epoch,fingerprint',s);self.assertIn('response.statusCode==403',s)
    def test_ad_separation(self):
        a=mobile('services/auth_api.dart');w=mobile('widgets/sponsor_placement_r70.dart');self.assertIn('Subscription055i.confirmedFree(account)',a);self.assertIn("{'browse','availability'}.contains(data?['action'])",a);self.assertIn('AuthApi.mayDisplayUnsolicitedAds',w);self.assertNotIn('!AuthApi.hasUnlimitedAcademicUsage',w)
    def test_signout_cleanup_is_narrow(self):
        a=mobile('services/auth_api.dart');self.assertIn("_signingOut && path=='push/registration/' && method=='DELETE' && data==null && _access!=null",a);self.assertIn('beginSignOut();',a);self.assertIn('_sessionEpoch++;',a)
    def test_display_boundary_and_existing_foreground(self):
        m=mobile('main.dart');self.assertIn('AuthApi.nextDisplayBoundary',m);self.assertIn('ensureVisualUpdate()',m);self.assertIn('_displayBoundary?.cancel()',m);self.assertIn('requiresUnlock: () async',m);self.assertIn('AuthApi.loadMe()',m)
    def test_transient_academic_output_invalidated(self):
        for f in ('academic_feature_r162.dart','campus_ai_r161.dart','academic_assistant_r90.dart'):
            s=mobile('screens/'+f);self.assertIn('AuthApi.remoteAccessFingerprint',s);self.assertIn('remotePolicyChanges.addListener',s)
        self.assertIn('careerAccess=info[\'paid\']==true&&AuthApi.currentPremiumAccess',mobile('screens/campus_ai_r161.dart'))
    def test_account_bound_cache_and_rights(self):
        for f in ('dashboard_sync_m16.dart','local_inbox053.dart'):
            s=mobile('services/'+f);self.assertIn('AuthApi.sessionGeneration',s)
        self.assertIn('_authorityFingerprint == AuthApi.remoteAccessFingerprint',mobile('services/dashboard_sync_m16.dart'))
        for f in ('server_export055.dart','quick_cv034e.dart','manual_backup051_screen.dart','network_search055n.dart','local_inbox053_screen.dart'):
            self.assertIn('AuthApi.sessionGeneration',mobile('screens/'+f))
        self.assertIn('requireAccount();\n      final path=await FilePicker',mobile('screens/server_export055.dart'))
    def test_link_and_retirement(self):
        self.assertIn('await AuthApi.loadMe()',mobile('screens/campus_network050.dart'));self.assertIn('opportunities/$opportunityId/detail/',mobile('screens/campus_network050.dart'));self.assertIn('if(feature==\'pulse\')return false;',mobile('services/auth_api.dart'));self.assertNotIn('communityPulse(',mobile('screens/home_screen.dart'));self.assertIn('_reviewProgressR96',mobile('screens/home_screen.dart'))
if __name__=='__main__':unittest.main()
