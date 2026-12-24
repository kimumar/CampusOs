import re, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'mobile/lib'
def read(n):return (ROOT/n).read_text()
class NavigationR84(unittest.TestCase):
    def test_root_is_retained_tab_shell(self):
        shell=read('widgets/campus_tab_shell_r84.dart'); main=read('main.dart'); home=read('screens/home_screen.dart')
        for x in ('IndexedStack','visited.contains(index)','TickerMode','PopScope','select(0)','CampusHomeNavigation056'):
            self.assertIn(x,shell)
        self.assertIn('return CampusTabShellR84(',main);self.assertIn('AuthApi.sessionGeneration',main)
        self.assertNotIn('bottomNavigationBar:',home)
        self.assertIn('Navigator.of(context).popUntil((route)=>route.isFirst)',main)
    def test_quick_tools_before_dashboard_and_directory_single_route(self):
        home=read('screens/home_screen.dart'); self.assertLess(home.index('buildQuickToolsR84(wide)'),home.index('buildAcademicAssistant(),'))
        self.assertIn('epoch == AuthApi.sessionGeneration && selected != null',home)
        self.assertIn('Navigator.of(context).pop(tool)',read('screens/academic_directory_r84.dart'))
    def test_every_registry_entry_has_dispatch(self):
        directory=read('screens/academic_directory_r84.dart');home=read('screens/home_screen.dart')
        names=re.findall(r'^  (\w+)\(',directory.split('  const AcademicToolR84')[0],re.M)
        self.assertGreaterEqual(len(names),20);self.assertEqual(len(set(names)),len(names))
        for name in names:self.assertIn('AcademicToolR84.'+name,home)
        for path in ('AcademicCoachM02(initialTab:1)','AcademicCoachM02(initialTab:2)','AcademicIntelligenceM02(initialSection:1)','AcademicIntelligenceM02(initialSection:2)','AcademicCoachM02(initialTomorrow:true)','AcademicIntelligenceM02(initialSection:0,openRecovery:true)'):
            self.assertIn(path,home)
        self.assertIn('await _quickStudy()',home);self.assertIn("AcademicQuotaM24.use('quick_study')",home)
    def test_pins_are_account_scoped_and_plus_only(self):
        home=read('screens/home_screen.dart');self.assertIn("AcademicM02Storage.write('dashboard_layout_m24'",home)
        self.assertIn('AuthApi.hasUnlimitedAcademicUsage?_pinnedTools:_defaultQuickTools',home)
        self.assertIn('pins.length<6',home)
    def test_career_and_campus_routes_keep_authorization(self):
        c=read('screens/campus_career056.dart');self.assertIn('AuthApi.canOpenPaidOnline',c);self.assertIn("AuthApi.canOpenCwic('opportunities/')",c)
        self.assertIn('CampusGigsScreen(initialSection:5)',c);self.assertIn('GigsTracker055l()',c)
        self.assertIn('active: widget.active && _selected==1',c)
        self.assertIn('widget.active&&ModalRoute.of(context)?.isCurrent==true',read('screens/campus_network050.dart'))
        self.assertIn('connect/registry/',read('screens/campus_life_screen056.dart'))
    def test_no_empty_plan_quota_charge(self):
        t=read('screens/academic_coach_m02.dart');self.assertLess(t.index('No plan allowance used.'),t.index('await AcademicQuotaM24.use(operation'))
    def test_context_specific_help(self):
        for p in ('academic_coach_m02','academic_intelligence_m02'):
            self.assertIn('FeatureHelpM01(feature: [',read('screens/'+p+'.dart'))
        for p in ('home_screen','academic_directory_r84','profile_screen','subscription055i_screen'):
            self.assertNotIn('FeatureHelpM01(',read('screens/'+p+'.dart'))
