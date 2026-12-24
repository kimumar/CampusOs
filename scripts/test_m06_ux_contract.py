"""Static source contracts only; Flutter execution is a separate gate."""
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(name):return (ROOT/'mobile/lib'/name).read_text(encoding='utf-8')
class M06UXContract(unittest.TestCase):
    def test_local_help_visible_accessible_and_scrollable(self):
        text=read('widgets/feature_help_m01.dart')
        for value in ("Text('How to use')",'Icons.help_outline, size: 18','Size(48, 48)','useSafeArea: true','SingleChildScrollView','${i + 1}','Navigator.of(sheetContext).pop()'):
            self.assertIn(value,text)
        self.assertNotIn('AuthApi',text)
    def test_auth_six_modes_have_local_help(self):
        text=read('core/auth_help_m06.dart')
        for mode in ('login','register','verify','resend','forgot','reset'):
            self.assertIn("'"+mode+"': (",text)
        self.assertIn('AuthHelpM06.forMode(mode)',read('screens/auth_screen.dart'))
    def test_compact_forms_keep_header_form_and_save_scrollable(self):
        text=read('widgets/campus_form_sheet.dart')
        for value in ('viewInsets.bottom','if (compact) {','return SingleChildScrollView','children: [header, form, footer]','onPrimaryPressed','helpSteps.isNotEmpty'):
            self.assertIn(value,text)
        for file in ('courses_screen.dart','lecture_timetable_screen.dart'):
            self.assertIn('helpSteps: const',read('screens/'+file))
    def test_deadline_controller_lifetime(self):
        text=read('screens/academic_planner_screen.dart')
        self.assertIn('retainedCampusSheet<Map<String, dynamic>>',text)
        self.assertNotIn('Duration(milliseconds: 400)',text)
        self.assertIn('Choose the deadline type, course and due date before saving.',text);self.assertEqual(text.count('FeatureHelpM01('),1)
    def test_home_nav_kept_at_all_widths(self):
        text=read('widgets/campus_tab_shell_r84.dart');nav=read('widgets/campus_home_navigation056.dart')
        self.assertIn('bottomNavigationBar: CampusHomeNavigation056(',text)
        for label in ("'Home'","'Campus\\nLife'","'WorkLife\\nTools'","'Gigs'","'Profile'"):
            self.assertIn(label,nav)
        self.assertEqual(nav.count('NavigationDestination('),5)
        self.assertIn('scrollDirection: Axis.horizontal',nav)
    def test_home_help_and_locked_state_guards(self):
        text=read('screens/home_screen.dart')
        for feature in ('Home and navigation','Campus Pulse'):
            self.assertNotIn("feature: '"+feature+"'",text)
        self.assertIn('if(!AuthApi.hasUsableAccess',text)
        self.assertIn('if (!AuthApi.onlineSessionVerified)',text)
        self.assertIn('FeatureHelpM01.barHeight(context)',read('screens/academic_intelligence_m02.dart'))
    def test_all_fixed_help_appbars_use_scaled_height(self):
        for p in (ROOT/'mobile/lib/screens').glob('*.dart'):
            text=p.read_text(encoding='utf-8')
            self.assertNotIn('Size.fromHeight(48), child: Align(alignment: Alignment.centerRight, child: FeatureHelpM01',text,p.name)
    def test_free_calculator_and_review_help(self):
        text=read('screens/restricted_campus_home.dart')
        self.assertIn("feature: 'Free GPA calculator'",text)
        self.assertNotIn("feature: 'Trial identity review'",text)
        self.assertIn('Campus Walk Plus',text)
