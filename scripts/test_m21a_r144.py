"""Portable M21A rules and integration-contract checks; native ORM tests separate."""
import sys,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from types import ModuleType,SimpleNamespace
from unittest.mock import patch
from accounts.competition_enrollment_rules_r144 import enrollment_open,page,revision,check_revision,own_status
from accounts.championship_rules_r101 import select_representatives
from cwic.assistant_contract_r136 import Authority,ContractDenied,deterministic,issue_confirmation
ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,10,tzinfo=timezone.utc)
class EnrollmentRules(unittest.TestCase):
    def kwargs(self):return dict(now=NOW,starts=NOW+timedelta(seconds=1),enabled=True,accepting=True,funded=True,final=False,joined=False,qualified=True,count=4,limit=5,team_available=True)
    def test_open_boundary(self):
        self.assertTrue(enrollment_open(**self.kwargs()))
        for value in (NOW,NOW-timedelta(seconds=1)):
            self.assertFalse(enrollment_open(**{**self.kwargs(),'starts':value}))
    def test_all_denials(self):
        for k,v in [('enabled',False),('accepting',False),('funded',False),('final',True),('joined',True),('qualified',False),('team_available',False),('count',5),('count',6)]:
            with self.subTest(k=k):self.assertFalse(enrollment_open(**{**self.kwargs(),k:v}))
    def test_bad_inputs(self):
        for k,v in [('count',True),('count',1001),('limit',0),('starts',NOW.replace(tzinfo=None))]:
            with self.subTest(k=k),self.assertRaises(ValueError):enrollment_open(**{**self.kwargs(),k:v})
        for offset,limit in [(-1,1),(501,1),(0,11),(0,True)]:
            with self.assertRaises(ValueError):page(offset,limit)
        self.assertEqual(page(500,10),(500,10))
    def test_stale_revision(self):
        v=revision(2,3,0);self.assertEqual(v,'2:3:0');check_revision(v,v)
        for x in ('2:4:0','3:3:0','2:3:5',None):
            with self.assertRaises(ValueError):check_revision(x,v)
        with self.assertRaises(ValueError):revision(True,1,0)
    def test_representatives(self):
        rows=[('a','A',90,1),('b','A',80,1),('c','A',70,1),('d','B',60,1),('e','B',50,1),('f','B',0,1)]
        self.assertEqual(select_representatives(rows,2),{'A':['a','b'],'B':['d','e']})
        for value in ([*rows,('g','A',80,1)],[*rows,rows[0]],rows[:3]):
            with self.assertRaises(ValueError):select_representatives(value,2)
class Assistant(unittest.TestCase):
    def setUp(self):
        self.a=Authority('7','r',frozenset({'connect'}));self.u=SimpleNamespace(pk=7,is_authenticated=True)
        self.row=dict(id='c',title='Challenge',kind='general_knowledge',mode='individual',starts_at='start',ends_at='end',joined=False,membership_matches=False,qualification_required=True,qualified=True,can_join=True,state='enrollment_open',answers=['secret'],points=99,leaderboard=['secret'],teams=['private'],selected={'u':['private']},criteria='private')
        self.stub=ModuleType('accounts.competition_enrollment_r144');self.stub.listing=lambda u,o,l,**kw:dict(competitions=[self.row],next_offset=None,enabled=True)
    def call(self,**kw):
        with patch.dict(sys.modules,{'accounts.competition_enrollment_r144':self.stub}):return deterministic('competition.status.read',kw.get('args',{'limit':1}),self.a,kw.get('current',self.a),user=kw.get('user',self.u))
    def test_strict_projection(self):
        self.assertEqual(self.call()['competitions'],[own_status(self.row)])
        self.assertFalse(set(self.call()['competitions'][0])&{'answers','points','leaderboard','teams','selected','criteria'})
    def test_account_role_revocation(self):
        for kw in ({'user':SimpleNamespace(pk=8,is_authenticated=True)},{'current':Authority('7','other',self.a.features)},{'args':{'limit':11}},{'args':{'limit':1,'user':'8'}}):
            with self.assertRaises(ContractDenied):self.call(**kw)
        self.stub.listing=lambda *a,**kw:(_ for _ in ()).throw(PermissionError())
        with self.assertRaises(ContractDenied):self.call()
    def test_no_write(self):
        with self.assertRaises(ContractDenied):issue_confirmation('competition.status.read',{'limit':1},self.a,self.a,secret=b'x'*32,now=1)
        with self.assertRaises(ContractDenied):deterministic('competition.join',{'id':'c'},self.a,self.a,user=self.u)
class Integration(unittest.TestCase):
    def test_shared_write_and_revision(self):
        s=(ROOT/'backend/accounts/group_d_r70.py').read_text();j=s[s.index('def join('):s.index('def submit(')]
        for term in ('svc.lock()','current_user(user)','eligible(user,c)','funding(c)<configured_cap(r.payload)','Already enrolled','Roster full','verify_qualification(timed)','check_revision(expected','options(c,r,m,timed','svc.append(\'entrant\''):
            self.assertIn(term,j)
        self.assertLess(j.index('svc.lock()'),j.index('current_user(user)'));self.assertLess(j.index('verify_qualification(timed)'),j.index("svc.append('entrant'"))
    def test_qualification_uses_final(self):
        s=(ROOT/'backend/accounts/championship_r101.py').read_text();self.assertIn('qualifying_roster(q[\'campaign\'],p.payload[\'policy\'][\'team_size\'])!=q',s);self.assertIn('d.checked_final(previous)',s)
    def test_browser_guards(self):
        s=(ROOT/'backend/accounts/competition_web_r144.py').read_text();h=(ROOT/'backend/accounts/templates/accounts/competition_r144.html').read_text();u=(ROOT/'backend/config/urls.py').read_text()
        for term in ('@student_route','@csrf_protect','_marker_valid(request)','current_user(request.user)','d.join(u,cid,team,expected=expected,integrity_ack='):self.assertIn(term,s)
        for term in ('csrf_token','account_marker','item.revision','name="consent"','item.can_join'):self.assertIn(term,h)
        # M23A adds post-round provisional/public final rankings, not assessment answers.
        for term in ('item.points','item.answers','item.selected','timed_start'):self.assertNotIn(term,h)
        projection=(ROOT/'backend/accounts/competition_enrollment_r144.py').read_text()
        self.assertIn("elif now>=end and opts['integrity']['protected']:board=d.standings(cid)",projection)
        self.assertIn("('label','rank','numerator','denominator','members')",projection)
        self.assertIn('if item.result_final',h)
        self.assertLess(u.index('app/campus-life/competitions/'),u.index('app/campus-life/<str:section>/'))
    def test_shared_mobile_and_no_cash(self):
        s=(ROOT/'backend/accounts/group_d_views_r70.py').read_text();self.assertIn("'can_join':enrollment['can_join']",s);self.assertIn('championship.verify_qualification(timed_plan)',s)
        for f in ('competition_enrollment_r144.py','competition_web_r144.py','competition_enrollment_rules_r144.py'):
            self.assertNotIn('transfer(',(ROOT/'backend/accounts'/f).read_text())
