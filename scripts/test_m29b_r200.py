"""Portable executable browser projection tests; real session/database tests are staged separately."""
import ast, json, unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from hmac import compare_digest
ROOT=Path(__file__).resolve().parents[1]

def source(name):return (ROOT/name).read_text()
def functions(file,names,globals_):
    tree=ast.parse(source(file));tree.body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    exec(compile(tree,file,'exec'),globals_);return globals_

HELPER='backend/accounts/browser_entitlement_r200.py'
class BrowserProjection(unittest.TestCase):
    def setUp(self):
        self.fn=functions(HELPER,{'witness_material','unchanged'},{'json':json,'constant_time_compare':compare_digest})
        self.state={'state':'lifetime','paid_access':True,'academic_access':True,'lifetime':True,'expires_at':None,'paid_expires_at':None,'features':{'account':True,'gigs':True},'paid_features':['gigs'],'maintenance_mode':False,'remote_disabled_features':[]}
        self.params={'identity':['1','epoch'],'session':'s','legal':[False,False],'university':10,'memberships':[[[1,2,'200']],[]],'commercial':1,'quota':1}
    def material(self,state=None,**changes):return self.fn['witness_material'](self.state if state is None else state,**(self.params|changes))
    def test_stable_and_volatile_excluded(self):
        self.assertEqual(self.material(),self.material(dict(self.state,used=10,checked_at='new')))
        self.assertEqual(self.material(),self.material(dict(reversed(list(self.state.items())))))
    def test_all_authority_dimensions_change_witness(self):
        base=self.material()
        for key,value in [('identity',['2','epoch']),('identity',['1','new']),('session','new'),('legal',[True,False]),('university',11),('memberships',[[],[]]),('commercial',2),('quota',2)]:
            with self.subTest(key=key):self.assertNotEqual(base,self.material(**{key:value}))
    def test_downgrade_and_policy_change(self):
        for key,value in [('state','expired'),('paid_access',False),('academic_access',False),('lifetime',False),('expires_at',datetime.now(timezone.utc)+timedelta(days=1)),('paid_expires_at',datetime.now(timezone.utc)),('features',{'account':True,'gigs':False}),('maintenance_mode',True),('remote_disabled_features',['gigs']),('paid_features',[])]:
            with self.subTest(key=key):self.assertNotEqual(self.material(),self.material(self.state|{key:value}))
    def test_comparison(self):
        f=self.fn['unchanged'];self.assertTrue(f({'token':'a'},{'token':'a'}));self.assertFalse(f({'token':'a'},{'token':'b'}));self.assertFalse(f(None,{'token':'a'}))
    def test_session_identity_and_revocation(self):
        user=SimpleNamespace(pk=1,get_session_auth_hash=lambda:'hash'); query=Mock();query.first.return_value=user;model=Mock();model.objects.filter.return_value=query
        store=Mock();store.load.return_value={'id':'1','hash':'hash'};engine=Mock();engine.SessionStore.return_value=store
        f=functions(HELPER,{'current_student'},{'StudentUser':model,'settings':SimpleNamespace(SESSION_ENGINE='test'),'import_module':lambda _:engine,'SESSION_KEY':'id','HASH_SESSION_KEY':'hash','constant_time_compare':compare_digest})['current_student']
        req=SimpleNamespace(user=SimpleNamespace(pk=1,is_authenticated=True),session=SimpleNamespace(session_key='s'))
        self.assertIs(f(req),user);model.objects.filter.assert_called_with(pk=1,is_active=True,email_verified=True,is_staff=False,is_superuser=False)
        for payload in ({},{'id':'2','hash':'hash'},{'id':'1','hash':'changed'}):
            store.load.return_value=payload
            with self.assertRaises(PermissionError):f(req)
        req.session.session_key=None
        with self.assertRaises(PermissionError):f(req)
    def test_all_registered_app_private_routes_share_boundary(self):
        # Explicit route inventory (aliases and imported delegates included). Verify decorator on each private view.
        routes={'student_web_r133':('home','gigs','detail','preference','save_job','promoted','sign_out','entitlement_check'),'student_opportunities_r137':('opportunities','opportunity_detail','opportunity_track'),'academic_web_r141':('workspace',),'planning_web_r156':('workspace',),'chat_web_r161':('workspace',),'generation_web_r158':('workspace',),'assessment_web_r147':('practice','championship'),'coding_web_r149':('student',),'finalist_web_r153':('student',),'competition_web_r144':('workspace',),'class_web_r182':('workspace',),'support_web_r182':('workspace',),'student_recovery_r138':('recovery','sync'),'revision_web_r146':('workspace',),'study_material_web_r143':('workspace',),'campus_life_web_r142':('workspace',),'staff_invitation_views_r177':('invitation_page',),'university_preference_views_m27a':('page',),'assessment_guard_views_r155':('browser_access',)}
        for module,names in routes.items():
            defs={n.name:n for n in ast.parse(source('backend/accounts/'+module+'.py')).body if isinstance(n,ast.FunctionDef)}
            for name in names:
                with self.subTest(module=module,name=name):self.assertIn('student_route',[ast.unparse(x) for x in defs[name].decorator_list])
        self.assertIn('@student_route\n@csrf_protect',source('backend/cwic/vision_api_r187.py'))
    def test_no_new_private_storage_or_polling(self):
        js=source('backend/accounts/static/accounts/browser_entitlement_r200.js'); self.assertNotIn('setInterval',js);self.assertNotIn('localStorage',js);self.assertNotIn('indexedDB',js);self.assertIn("cache:'no-store'",js)
    def test_actual_entry_and_return_boundary(self):
        s=source('backend/accounts/student_web_r133.py'); self.assertIn('request.user=current_student(request)',s);self.assertIn('unchanged(request.cw_browser_access,browser_snapshot(request,current))',s);self.assertIn('add_never_cache_headers(response)',s)
        self.assertIn('fresh_content_state(user,\'cv\')',source('backend/accounts/cv_builder034.py'))
if __name__=='__main__':unittest.main()
