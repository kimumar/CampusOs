"""Portable scoped tests; no Django/Flutter execution is implied."""
import ast, unittest
from pathlib import Path
from unittest.mock import Mock
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
def read(name): return (ROOT/name).read_text()
class Integration(unittest.TestCase):
    def setUp(self):
        self.src=read('backend/accounts/student_hub_web_r249.py')
        tree=ast.parse(self.src)
        keep=[n for n in tree.body if (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in ('HOSTS','SECTIONS') for t in n.targets)) or (isinstance(n,ast.FunctionDef) and n.name in ('eligible','overview_promotion'))]
        self.delivery=SimpleNamespace(placement_context_allowed=Mock(return_value=True),serve=Mock(return_value={'token':'test'}))
        self.enabled=Mock(return_value=True)
        self.ns={'delivery':self.delivery,'placements_enabled':self.enabled,'uuid4':lambda:'test-visit','reverse':lambda name,kwargs:kwargs['host']}
        exec(compile(ast.Module(body=keep,type_ignores=[]),'<projection>','exec'),self.ns)
    def test_only_approved_overview_hosts(self):
        for host in ('chat','worklife','payment','notes','assessment','unknown'):
            self.assertFalse(self.ns['eligible'](object(),host))
            self.assertFalse(self.ns['overview_promotion'](object(),host)['placement_available'])
        self.delivery.serve.assert_not_called()
    def test_denied_never_serves(self):
        self.delivery.placement_context_allowed.return_value=False
        self.assertIsNone(self.ns['overview_promotion'](object(),'hub')['promotion'])
        self.delivery.serve.assert_not_called()
    def test_recheck_after_serve(self):
        self.delivery.placement_context_allowed.side_effect=[True,False]
        self.assertFalse(self.ns['overview_promotion'](object(),'hub')['placement_available'])
        self.delivery.serve.assert_called_once()
    def test_disabled_or_no_card(self):
        self.enabled.return_value=False
        self.assertFalse(self.ns['overview_promotion'](object(),'finance')['placement_available'])
        self.delivery.serve.assert_not_called()
        self.enabled.return_value=True;self.delivery.serve.return_value=None
        self.assertFalse(self.ns['overview_promotion'](object(),'finance')['placement_available'])
    def test_post_and_routes(self):
        self.assertIn('@csrf_protect\n@require_POST\ndef interaction',self.src)
        self.assertIn('not _marker_valid(request) or not eligible(request.user,host)',self.src)
        self.assertIn('delivery.internal_interaction(user,token,placement',self.src)
        s=read('backend/accounts/templates/accounts/student_web_r133.html');a=s.index('class="cw-primary-nav"');b=s.index('</nav>',a)
        self.assertEqual(s[a:b].count('<a href='),6)
        for label in ('Home','Campus Life','Student Hub','Gigs','Campus AI','Profile'):self.assertIn('>'+label+'</a>',s[a:b])
    def test_home_and_hub_order(self):
        s=read('backend/accounts/templates/accounts/student_home_r249.html')
        self.assertEqual([s.index(x) for x in ('Today’s briefing','placement_card_r249','Daily Missions','My Study Plan','Academic statistics','Academic Tools')],sorted(s.index(x) for x in ('Today’s briefing','placement_card_r249','Daily Missions','My Study Plan','Academic statistics','Academic Tools')))
        s=read('backend/accounts/templates/accounts/student_hub_r249.html');self.assertLess(s.index('My Documents'),s.index('placement_card_r249'));self.assertLess(s.index('placement_card_r249'),s.index('Personal Planner'))
        self.assertNotIn('placement_card_r249',read('backend/accounts/templates/accounts/study_material_r143.html'))
    def test_existing_registry_projection(self):
        s=read('backend/cwic/student056.py');self.assertIn('return registry_projection(request)',s);self.assertIn('course__unit__university_id=m.unit.university_id',s);self.assertIn("if not access(request,'connect')",s)
        s=read('backend/accounts/campus_life_web_r142.py');self.assertIn('registry_projection(SimpleNamespace(user=user,query_params=request.GET))',s)
    def test_native_scope(self):
        s=read('mobile/lib/main.dart');self.assertIn('StudentHubR249(active: active)',s)
        s=read('mobile/lib/screens/student_hub_r249.dart');self.assertIn('RemoteFeatureGateR36',s);self.assertIn('SharedMaterials034e()',s);self.assertIn('WorkLifeToolsScreen056()',s)
        self.assertNotIn('SponsorPlacementR70',read('mobile/lib/screens/worklife_tools_screen056.dart'))
        s=read('mobile/lib/core/app_theme.dart');self.assertIn('stops:const [0,.53,1]',s);self.assertIn('colors.primaryContainer,colors.surface,colors.tertiaryContainer',s)
if __name__=='__main__':unittest.main()
