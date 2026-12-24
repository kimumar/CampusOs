"""Portable boundary checks for existing M44B adapters; no Django runtime claim."""
import ast,re,unittest
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
def text(p):return (ROOT/p).read_text()
P='backend/accounts/student_profile_web_r251.py'
class Post(dict):
    def getlist(self,k):
        v=self[k];return v if isinstance(v,list) else [v]
class Profile(unittest.TestCase):
    def helper(self,name,**context):
        node=next(x for x in ast.parse(text(P)).body if isinstance(x,ast.FunctionDef) and x.name==name)
        ns=dict(context);exec(compile(ast.Module(body=[node],type_ignores=[]),P,'exec'),ns);return ns[name]
    def test_fields(self):
        f=self.helper('fields',_marker_valid=lambda r:r.valid)
        good=Post(csrfmiddlewaretoken='x',account_marker='y',action='invite')
        self.assertTrue(f(SimpleNamespace(POST=good,valid=True),{'action'}))
        for body,valid in [(good,False),(Post(good,foreign='x'),True),(Post(good,action=['invite','invite']),True),(Post(account_marker='y',action='invite'),True)]:
            self.assertFalse(f(SimpleNamespace(POST=body,valid=valid),{'action'}))
    def test_links(self):
        f=self.helper('inbox_links',reverse=lambda name,**kw:name+str(kw))
        self.assertIn('cw_student_circle_r241',f({'kind':'circle','path':'circles/12/sessions/'}))
        for path in ['https://example.com','circles/1/sessions/../../','circles/0/sessions/','circles/9999999999999999999/sessions/']:
            self.assertEqual(f({'kind':'circle','path':path}),'')
        self.assertEqual(f({'kind':'service_notice','path':'javascript:alert(1)'}),'')
    def test_sensitive_actions(self):
        s=text(P);self.assertIn('max_age=300',s);self.assertIn("proof['marker']!=_form_marker(request)",s);self.assertIn("policy_revision=proof['revision']",s);self.assertIn("request.POST['confirm']!='yes'",s);self.assertIn('change_password_data(',s);self.assertIn('logout(request)',s)
        t=text('backend/accounts/templates/accounts/student_profile_services_r251.html');self.assertEqual(t.count('placement_card_r249.html'),1);self.assertLess(t.index('inbox_items=inbox_first'),t.index('placement_card_r249.html'));self.assertLess(t.index('placement_card_r249.html'),t.index('inbox_items=inbox_rest'));self.assertIn('if len(rows)>=2',s)
    def test_route_names_and_shared_theme(self):
        urls=text('backend/config/urls.py'); names=set(re.findall(r'name\s*=\s*[\'\"]([^\'\"]+)',urls))
        for f in ['student_home_r249','student_profile_r249','student_profile_services_r251','student_web_r133']:
            for name in re.findall(r"\{% url '([^']+)'",text('backend/accounts/templates/accounts/'+f+'.html')):self.assertIn(name,names)
        for f in ['campus_join','student_web_r133']:
            s=text('backend/accounts/templates/accounts/'+f+'.html');self.assertIn('auth_theme_r250.css',s);self.assertIn('auth_theme_resolved_r250.css',s)
    def test_native_handlers_reused(self):
        for path,name in [('backend/cwic/notification053.py','inbox'),('backend/cwic/completion055.py','notification_preferences'),('backend/accounts/views.py','change_password')]:
            n=next(n for n in ast.parse(text(path)).body if isinstance(n,ast.FunctionDef) and n.name==name);self.assertEqual(ast.unparse(n.body[0]),f'return {name}_data(request)')
