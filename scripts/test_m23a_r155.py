"""Frozen M23A behavioral source acceptance. In-memory query/lock fixtures do not
claim native DB transaction semantics; real service functions run unchanged."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
from types import ModuleType,SimpleNamespace as N
from unittest import TestCase
from unittest.mock import patch,Mock
import importlib.util,sys,re,hmac,threading
from concurrent.futures import ThreadPoolExecutor
import accounts
from accounts import integrity_rules_r151 as rules
from accounts.championship_rules_r101 import attempt_mapping,private_presentation
from accounts.assessment_guard_r147 import active
from cwic.assistant_contract_r136 import Authority,TOOLS,ContractDenied,deterministic
ROOT=Path(__file__).resolve().parents[1]

def lookup(row,key):
    cur=row
    for part in key.split('__'):
        cur=cur.get(part) if isinstance(cur,dict) else getattr(cur,part,None)
    return cur
class Q:
    def __init__(self,**kw):self.options=[kw] if kw else []
    def __or__(self,other):q=Q();q.options=self.options+other.options;return q
    def matches(self,row):return not self.options or any(matches(row,x) for x in self.options)
class OuterRef:
    def __init__(self,key):self.key=key
class Subquery:
    def __init__(self,values):self.values=values
class DeferredRows:
    def __init__(self,rows,kw):self.rows=rows;self.kw=kw
    def order_by(self,key):self.key=key;return self
    def values(self,key):self.field=key;return self
    def __getitem__(self,item):self.slice=item;return self
    def matching(self,row):return Rows(r for r in self.rows if matches(r,{k:lookup(row,v.key) if isinstance(v,OuterRef) else v for k,v in self.kw.items()})).order_by(self.key).values(self.field)[self.slice]
def matches(row,kw):
    for key,value in kw.items():
        path,_,op=key.rpartition('__')
        if op not in ('in','gte','gt','isnull','iregex'):path=key;op='eq'
        x=lookup(row,path)
        if isinstance(value,Subquery):
            if x not in value.values.matching(row):return False
        elif op=='in':
            if x not in value:return False
        elif op=='gte':
            if x is None or x<value:return False
        elif op=='gt':
            if x is None or x<=value:return False
        elif op=='isnull':
            if (x is None)!=value:return False
        elif op=='iregex':
            if not isinstance(x,str) or re.search(value,x,re.I) is None:return False
        elif x!=value:return False
    return True
class Rows(list):
    def filter(self,*qs,**kw):
        if any(isinstance(v,OuterRef) for v in kw.values()):return DeferredRows(self,kw)
        return Rows(r for r in self if all(q.matches(r) for q in qs) and matches(r,kw))
    def order_by(self,key):return Rows(sorted(self,key=lambda r:lookup(r,key.lstrip('-')),reverse=key.startswith('-')))
    def first(self):return self[0] if self else None
    def exists(self):return bool(self)
    def count(self):return len(self)
    def get(self,**kw):
        rows=self.filter(**kw)
        if len(rows)!=1:raise ValueError('Missing/conflicting row')
        return rows[0]
    def values(self,key):return [lookup(r,key) for r in self]
class Manager:
    def __init__(self,rows):self.rows=rows
    def filter(self,*q,**kw):return self.rows.filter(*q,**kw)
    def get(self,**kw):return self.rows.get(**kw)

class RealIntegrity(TestCase):
    def setUp(self):
        self.now=datetime(2026,12,11,tzinfo=timezone.utc);self.rows=Rows();self.questions=Rows();self.pubs=Rows();self.serial=1;self.lock=threading.RLock();self.user=N(pk='u');self.owner=N(pk='owner');self.other=N(pk='other');self.policy=N(pk=7,payload={'digest':'frozen'});self.plans={};self.protected={'c','final','c2'}
        names=('django.db','django.db.models','django.utils','django.utils.dateparse','django.utils.crypto','cwic.models','cwic.finance055k','accounts.campaigns_r64','accounts.business_m09','accounts.models','accounts.group_d_r70','accounts.competition_enrollment_r144')
        self.mods={n:ModuleType(n) for n in names};m=self.mods
        def atomic(fn):
            def wrap(*a,**kw):
                with self.lock:return fn(*a,**kw)
            return wrap
        m['django.db'].transaction=N(atomic=atomic);m['django.db.models'].Q=Q;m['django.db.models'].OuterRef=OuterRef;m['django.db.models'].Subquery=Subquery
        m['django.utils'].timezone=N(now=lambda:self.now);m['django.utils.dateparse'].parse_datetime=datetime.fromisoformat;m['django.utils.crypto'].salted_hmac=lambda *a,**kw:N(hexdigest=lambda:'a'*64);m['django.utils.crypto'].constant_time_compare=hmac.compare_digest
        m['cwic.models'].DomainEvent=N(objects=Manager(self.rows));m['cwic.finance055k'].source_evidence=lambda digest:None if digest=='valid' else (_ for _ in ()).throw(ValueError('Bad evidence'))
        m['accounts.models'].InstitutionalQuestionM02=N(objects=Manager(self.questions));m['accounts.models'].InstitutionalQuestionEventM02=N(objects=Manager(self.pubs))
        svc=m['accounts.campaigns_r64'];svc.PREFIX='p.';svc.lock=lambda:None;svc.append=self.append;svc.latest=lambda k,i:self.rows.filter(kind='p.'+k,payload__identity=i).order_by('-pk').first()
        m['accounts.business_m09'].owner=lambda u:None if u.pk=='owner' else (_ for _ in ()).throw(PermissionError('Owner required'))
        d=m['accounts.group_d_r70'];d.events=self.events;d.campaign=lambda cid:svc.latest('campaign',cid);m['accounts.competition_enrollment_r144'].current_user=lambda u:u
        self.modules=patch.dict(sys.modules,m);self.modules.start();self.addCleanup(self.modules.stop)
        self.attrs=patch.multiple(accounts,create=True,campaigns_r64=svc,group_d_r70=d);self.attrs.start();self.addCleanup(self.attrs.stop)
        spec=importlib.util.spec_from_file_location('accounts._integrity_r155_fixture',ROOT/'backend/accounts/integrity_r151.py');self.i=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.i)
        self.i.is_protected=lambda cid:cid in self.protected;self.i.policy=lambda cid:self.policy if cid in self.protected else None;self.i.entry_policy=lambda cid,e:self.i.policy(cid);self.i.plan_prompts=lambda cid:self.plans.get(cid,[])
        self.e=self.append('entrant','entry',{'campaign':'c','entrant':'u'},self.user)
    def append(self,kind,identity,data,actor):
        self.serial+=1;r=N(pk=self.serial,kind='p.'+kind,created_at=self.now,payload={**data,'identity':identity,'actor':str(actor.pk)});self.rows.append(r);return r
    def events(self,k,cid):return self.rows.filter(kind='p.'+k,payload__campaign=cid)
    def attempt(self,cid='c',kind='timed_attempt',uid='u',protected=True):
        return self.append(kind,'attempt-'+str(self.serial),{'campaign':cid,'entrant':uid,'started_at':self.now.isoformat(),'deadline':(self.now+timedelta(minutes=5)).isoformat(),'client_binding':'a'*64,**({'integrity_policy':7,'integrity_digest':'frozen'} if protected else {})},N(pk=uid))
    def test_recovery_transfer_replay_and_deadline(self):
        a=self.attempt();deadline=a.payload['deadline'];self.i.check_attempt('c',self.e,a,'a'*64)
        with self.assertRaises(PermissionError):self.i.check_attempt('c',self.e,a,'b'*64)
        with self.assertRaises(ValueError):self.i.request_recovery(self.user,'c','a'*64)
        self.now+=timedelta(seconds=1);r=self.i.request_recovery(self.user,'c','b'*64)
        self.assertEqual(self.i.request_recovery(self.user,'c','b'*64).pk,r.pk)
        with self.assertRaises(PermissionError):self.i.approve_recovery(self.other,'c',r.payload['identity'],'valid','Review')
        self.now+=timedelta(seconds=1);ap=self.i.approve_recovery(self.owner,'c',r.payload['identity'],'valid','Supervised identity verified')
        self.assertEqual(a.payload['deadline'],deadline);self.assertEqual(self.i.current_binding('c',a),'b'*64)
        self.i.check_attempt('c',self.e,a,'b'*64)
        with self.assertRaises(PermissionError):self.i.check_attempt('c',self.e,a,'a'*64)
        with self.assertRaises(ValueError):self.i.approve_recovery(self.owner,'c',r.payload['identity'],'valid','Replay')
        ap.payload['new_binding']='c'*64
        with self.assertRaises(ValueError):self.i.current_binding('c',a)
    def test_recovery_expired_and_wrong_account(self):
        a=self.attempt();r=self.i.request_recovery(self.user,'c','b'*64)
        with self.assertRaises((ValueError,PermissionError)):self.i.request_recovery(self.other,'c','b'*64)
        self.now=datetime.fromisoformat(a.payload['deadline'])
        with self.assertRaises(ValueError):self.i.approve_recovery(self.owner,'c',r.payload['identity'],'valid','Expired')
        with self.assertRaises(ValueError):self.i.request_recovery(self.user,'c','c'*64)
    def test_exclusive_scope_and_expiry(self):
        a=self.attempt();self.i.exclusive('u','c','timed_attempt',self.now,True) # same attempt resume
        for cid,kind,protected in [('c','coding_attempt',True),('c2','timed_attempt',True),('ordinary','timed_attempt',False),('final','finalist_start_r153',True)]:
            with self.assertRaises(ValueError):self.i.exclusive('u',cid,kind,self.now,protected)
        self.i.exclusive('other','c2','timed_attempt',self.now,True)
        self.now=datetime.fromisoformat(a.payload['deadline']);self.i.exclusive('u','c2','timed_attempt',self.now,True)
        self.attempt('ordinary',protected=False);self.i.exclusive('u','ordinary2','timed_attempt',self.now,False)
        with self.assertRaises(ValueError):self.i.exclusive('u','c2','timed_attempt',self.now,True)
    def test_concurrent_start_under_shared_writer(self):
        # Portable serialized writer rehearsal; actual PostgreSQL locking is separate native fixture.
        def start(cid):
            with self.lock:
                try:self.i.exclusive('u',cid,'timed_attempt',self.now,True);self.attempt(cid);return True
                except ValueError:return False
        with ThreadPoolExecutor(2) as pool:results=list(pool.map(start,['c','c2']))
        self.assertEqual(sorted(results),[False,True]);self.assertEqual(len(self.rows.filter(kind='p.timed_attempt')),1)
    def test_guard_account_wide_early_submit_and_deadline(self):
        a=self.attempt();self.append('timed_result','done',{'campaign':'c','entrant':'u','attempt':a.pk},self.user)
        self.assertTrue(active(self.user,self.now,protected_only=True));self.assertFalse(active(self.other,self.now))
        self.assertFalse(active(self.user,datetime.fromisoformat(a.payload['deadline']),protected_only=True))
        self.attempt('ordinary',uid='other',protected=False);self.assertTrue(active(self.other,self.now));self.assertFalse(active(self.other,self.now,protected_only=True))
        self.attempt('final',kind='finalist_start_r153',uid='other');self.assertTrue(active(self.other,self.now,protected_only=True))
    def test_publication_reserved_plans_and_historical_published(self):
        self.plans['c']=['Secret   prompt?'];self.append('campaign','c',{'state':'approved','terms':{'kind':'challenge'},'ends_at':(self.now+timedelta(hours=1)).isoformat()},self.owner);self.append('competition','c',{},self.owner)
        for value in ['secret prompt?',' Secret\tPROMPT? ']:
            with self.assertRaises(ValueError):self.i.assert_practice_publishable(value)
        self.i.assert_practice_publishable('Different question')
        self.questions.append(N(pk=1,state='published',question='Prior  prompt?'))
        with self.assertRaises(ValueError):self.i.assert_private_prompts(['prior prompt?'])
        self.questions[0].state='revoked';self.pubs.append(N(question_id=1,action='publish'))
        with self.assertRaises(ValueError):self.i.assert_private_prompts(['prior\n prompt?'])
        self.i.assert_private_prompts(['new question'])
    def test_finalist_tasks_reserved_after_round(self):
        self.append('campaign','final',{'state':'closed','terms':{'kind':'challenge'},'ends_at':(self.now-timedelta(hours=1)).isoformat()},self.owner)
        self.append('finalist_case_r153','case',{'campaign':'final','challenge':{'tasks':{'fresh_problem':'Unseen  problem','reasoning':'Explain reasoning'}}},self.owner)
        with self.assertRaises(ValueError):self.i.assert_practice_publishable('UNSEEN problem')
        self.i.assert_practice_publishable('Different prompt')
        self.append('final_result','final',{'campaign':'final'},self.owner);self.i.assert_practice_publishable('Unseen problem')
    def test_accessible_exception_frozen_and_duplicate(self):
        self.assertFalse(self.i.clipboard_allowed('c','u'))
        self.append('campaign','c',{'state':'approved','starts_at':(self.now+timedelta(hours=1)).isoformat()},self.owner)
        with self.assertRaises(PermissionError):self.i.accommodate(self.other,'c','u','Access','valid')
        r=self.i.accommodate(self.owner,'c','u','Accessible input method','valid');self.assertTrue(self.i.clipboard_allowed('c','u'));self.assertFalse(self.i.clipboard_allowed('c','other'))
        with self.assertRaises(ValueError):self.i.accommodate(self.owner,'c','u','Duplicate','valid')
        r.payload['policy']=99
        with self.assertRaises(ValueError):self.i.clipboard_allowed('c','u')
    def test_receipt_replay_future_question_and_expiry(self):
        q=[{'id':'q1','prompt':'First','options':['a','b','c','d'],'correct':0,'points':5},{'id':'q2','prompt':'Second','options':['1','2','3','4'],'correct':1,'points':5}];a=self.attempt();a.payload['transport_map']=attempt_mapping(q)
        ordered=private_presentation(q,a.payload['identity'],a.payload['transport_map']);first,second=[row['id'] for row in ordered];p=self.i.present('c',a,q,self.now);self.assertEqual([x['id'] for x in p['questions']],[first]);self.assertNotIn(second,str(p))
        with self.assertRaises(ValueError):self.i.commit('c',a,q,{second:None},self.now,self.user)
        with self.assertRaises(PermissionError):self.i.commit('c',a,q,{first:None},self.now,self.other)
        self.i.commit('c',a,q,{first:None},self.now,self.user);self.i.commit('c',a,q,{first:None},self.now,self.user)
        self.assertEqual(len(self.i.receipts('c',a)),1);self.assertEqual(self.i.present('c',a,q,self.now)['questions'][0]['id'],second)
        with self.assertRaises(ValueError):self.i.commit('c',a,q,{first:1},self.now,self.user)
        self.now=datetime.fromisoformat(a.payload['deadline'])
        with self.assertRaises(ValueError):self.i.commit('c',a,q,{second:None},self.now,self.user)

class AlternateEntry(TestCase):
    def test_all_assistant_read_routes_and_inflight_recheck(self):
        u=N(pk='u',is_authenticated=True);auth=Authority('u','r',frozenset(t.feature for t in TOOLS.values()))
        for name,tool in TOOLS.items():
            if tool.confirms or name=='competition.status.read':continue
            args={k: ('x' if typ is str else True if typ is bool else 1) for k,typ,*_ in tool.fields}
            with self.subTest(name=name),patch('accounts.assessment_guard_r147.active',return_value=True),patch('cwic.assistant_contract_r136._deterministic_read') as read:
                with self.assertRaises(ContractDenied):deterministic(name,args,auth,auth,user=u)
                read.assert_not_called()
            with patch('accounts.assessment_guard_r147.active',side_effect=[False,True]),patch('cwic.assistant_contract_r136._deterministic_read',return_value={'sensitive':'in flight'}):
                with self.assertRaises(ContractDenied):deterministic(name,args,auth,auth,user=u)
        with patch('accounts.assessment_guard_r147.active',return_value=True),patch('cwic.assistant_contract_r136._deterministic_read',return_value={'status':'own'}):
            self.assertEqual(deterministic('competition.status.read',{'limit':1},auth,auth,user=u),{'status':'own'})
    def test_surface_inventory_and_client_admission(self):
        def src(n):return (ROOT/n).read_text()
        # Direct API, browser routes, connected local actions and cached display gates.
        api=src('backend/accounts/urls.py');web=src('backend/config/urls.py')
        self.assertIn('academic/assessment-access/',api);self.assertLess(web.index('app/academic/assessment-access/'),web.index('app/academic/<str:kind>/'))
        for file,needle in [('backend/accounts/question_catalogue_m02.py','require_inactive'),('backend/accounts/assessment_web_r147.py','bank.require_user(user)'),('backend/cwic/academic_assistant_views_r90.py','authorize=lambda:permitted(request,origin)'),('backend/cwic/academic_assistant_views_r90.py','if not authorize()'),('backend/cwic/feature_gateway_r158.py','active(current)'),('backend/accounts/generation_web_r158.py','generation_owner(request.user,origin)'),('backend/accounts/academic_quota_views_m24.py','if restricted and active(request.user,protected_only=True)'),('backend/cwic/academic_views_m02.py','active(user,protected_only=True)'),('backend/accounts/study_material_web_r143.py','require_protected_inactive(owner)'),('backend/accounts/revision_web_r146.py','require_protected_inactive(owner)')]:self.assertIn(needle,src(file))
        q=src('mobile/lib/services/academic_quota_m24.dart');start=q.index('static Future<void> use(');self.assertLess(q.index('requireProtectedStudyAccess()',start),q.index('if(AuthApi.hasUnlimitedAcademicUsage)return',start))
        self.assertIn('AuthApi.protectedStudyFeatures.contains(feature)',src('mobile/lib/widgets/remote_feature_gate_r36.dart'))
        for file in ['study_material_r143.js','revision_r146.js','practice_evidence_r150.js']:self.assertIn('cwCheckStudyAccessR155',src('backend/accounts/static/accounts/'+file))
        self.assertIn("cache:'no-store'",src('backend/accounts/static/accounts/protected_study_r155.js'))
        for file,fn in [('backend/accounts/championship_r101.py','start'),('backend/accounts/coding_r149.py','start'),('backend/accounts/finalist_r153.py','start')]:
            section=src(file).split('def '+fn+'(',1)[1].split('\n\ndef ',1)[0];self.assertIn('svc.lock()',section);self.assertIn('select_for_update()',section)
