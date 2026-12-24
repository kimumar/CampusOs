import ast, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(p):return (ROOT/p).read_text(encoding='utf-8')
class AmbassadorVisibilityContract(unittest.TestCase):
    def test_designation_is_owner_appointment_not_subscription(self):
        source=read('backend/accounts/business_m09.py')
        fn=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='designated_ambassador')
        text=ast.get_source_segment(source,fn)
        self.assertIn("state__in=('invited', 'accepted', 'active')",text)
        self.assertIn('user=user',text);self.assertIn('verified_student(user)',text)
        self.assertNotIn('paid_until',text);self.assertNotIn('AmbassadorApplicationM12',text)
        self.assertIn('"ambassador_designated": designated_ambassador(user)',read('backend/accounts/views.py'))
    def test_profile_and_notification_route_share_gate(self):
        profile=read('mobile/lib/screens/profile_screen.dart')
        self.assertIn("if (AuthApi.canOpenAmbassadorCentre) _setting",profile)
        self.assertIn('if(AuthApi.canOpenAmbassadorCentre)Navigator',profile)
        self.assertIn('AuthApi.canOpenAmbassadorCentre',read('mobile/lib/screens/ambassador_m16_screen.dart'))
        self.assertIn("'ambassador_report'=>AuthApi.canOpenAmbassadorCentre",read('mobile/lib/screens/local_inbox053_screen.dart'))
        source=read('backend/accounts/business_views_m09.py')
        fn=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='student_api')
        body=ast.get_source_segment(source,fn)
        self.assertIn('designated=svc.designated_ambassador(request.user)',body)
        self.assertIn("centre=request.query_params.get('centre')=='1'",body)
        denied=next(n for n in fn.body if isinstance(n,ast.If) and ast.unparse(n.test)=='centre and (not designated)')
        self.assertIn('status=403',ast.get_source_segment(source,denied))
        self.assertTrue(any(isinstance(n,ast.Return) for n in denied.body))
        self.assertIn('designated_ambassador(request.user) and permits_notification',read('backend/cwic/notification053.py'))
    def test_no_help_on_root_or_nested_shared_forms(self):
        for f in ('home_screen.dart','campus_life_screen056.dart','campus_career056.dart','career_promo_m24.dart'):
            self.assertNotIn('FeatureHelpM01(',read('mobile/lib/screens/'+f),f)
        for f in ('campus_form_sheet.dart','campus_dialog.dart','play_billing_m01.dart','retention_home_m03.dart'):
            self.assertNotIn('FeatureHelpM01(',read('mobile/lib/widgets/'+f),f)
        self.assertNotIn('FeatureHelpM01(',read('mobile/lib/screens/profile_screen.dart')) # R83 owner exclusion
