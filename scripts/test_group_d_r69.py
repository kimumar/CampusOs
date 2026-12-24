"""Portable tests of directory validation/visibility and explicit source gates."""
import sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.merchant_directory_rules_r69 import profile,visible

class GroupD69(unittest.TestCase):
    def test_public_scope(self):
        self.assertEqual(profile(' Store ','Campus','Public number',None,True)['description'],'Store')
        for u in (True,False,0,-1,'1'):
            with self.assertRaises(ValueError):profile('Store','Campus','Public number',u,True)
        for text in ('',' '*5,'x'*601):
            with self.assertRaises(ValueError):profile(text,'Campus','Public number',None,True)
        with self.assertRaises(ValueError):profile('Store','Campus','Public number',None,1)
    def test_revoked_stale_wrong_audience(self):
        e={**profile('Store','Campus','Public number',3,True),'partner_revision':10}
        p={'state':'approved'}
        self.assertTrue(visible(e,p,10,{3}))
        for row,partner,rev,scope in [(e,p,10,set()),(e,p,11,{3}),(e,{'state':'suspended'},10,{3}),(e,None,10,{3}),({**e,'enabled':False},p,10,{3})]:
            self.assertFalse(visible(row,partner,rev,scope))
        self.assertTrue(visible({**e,'university':None},p,10,set()))
    def test_existing_service_and_no_default_activation(self):
        s=(ROOT/'backend/accounts/merchant_directory_views_r69.py').read_text()
        for needle in ["fresh_content_state(user,'connect')","getattr(settings,'CW_GROUP_D_PAID_PLACEMENTS_ENABLED',False)","serve(request.user,'student_deals',visit_id(",'@permission_classes([IsAuthenticated])','if not fresh(request)']:
            self.assertIn(needle,s)
        service=(ROOT/'backend/accounts/merchant_directory_r69.py').read_text()
        for needle in ['svc.lock()', 'svc.require_revision', 'source_evidence(evidence)','is_active=True,email_verified=True']:
            self.assertIn(needle,service)
        screen=(ROOT/'mobile/lib/screens/student_deals_r69.dart').read_text()
        for needle in ['FeatureHelpM01',"VoluntaryListingsM27B(placement:'student_deals')",'AuthApi.remotePolicyChanges','_epoch==AuthApi.sessionGeneration']:
            self.assertIn(needle,screen)
        widget=(ROOT/'mobile/lib/widgets/sponsor_placement_r70.dart').read_text()
        for needle in ['if(item==null)','final visit=AuthApi.newIdempotencyKey()','requested','if(!accessible || loading || requested)return','!AuthApi.hasUnlimitedAcademicUsage']:
            self.assertIn(needle,widget)
        self.assertNotIn('studentDealsPromotionR69()',screen)
        widget=(ROOT/'mobile/lib/widgets/sponsor_placement_r70.dart').read_text()
        for needle in ['final visit=AuthApi.newIdempotencyKey()', 'if(!accessible || loading || requested)return', 'if(!accessible || loading || requested)return', '!AuthApi.hasUnlimitedAcademicUsage', 'epoch==AuthApi.sessionGeneration', 'if(item==null)']:
            self.assertIn(needle,widget)
        self.assertNotIn('studentDealsPromotionR69()',screen)

if __name__=='__main__':unittest.main()
