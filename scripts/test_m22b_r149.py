"""Portable coding policy and integration tests; no external execution."""
import unittest
from pathlib import Path
from uuid import UUID
from accounts import coding_rules_r149 as r
ROOT=Path(__file__).resolve().parents[1]
A,B,C,D=[str(UUID(int=i)) for i in range(1,5)]

class CodingRules(unittest.TestCase):
    def setUp(self):
        self.args=dict(prompt='Return a sum',language='python',rubric=[{'label':'Correctness','points':60},{'label':'Clarity','points':20}],outputs=[{'prompt':'Output of 1+1','answer':'2','points':20}],duration=60,appeal_hours=24,judges=[A,B],arbiter=C,maximum=100)
        self.p=r.policy(**self.args)
    def test_canonical_plan(self):
        self.assertEqual(r.policy(**self.p,maximum=100),self.p)
        self.assertEqual(len(r.digest(self.p)),64)
    def test_keys_and_roles_never_presented(self):
        p=r.presentation(self.p);self.assertEqual(set(p),{'prompt','language','rubric','outputs'});self.assertEqual(p['outputs'],[{'prompt':'Output of 1+1','points':20}]);self.assertNotIn('answer',str(p))
    def test_exact_output_no_source_execution(self):
        dangerous='raise RuntimeError("never execute")\n'
        self.assertEqual(r.submission(self.p,dangerous,['2'])['objective'],20)
        for a in ('2 ',' 2','02','2\n',''):
            self.assertEqual(r.submission(self.p,dangerous,[a])['objective'],0)
        self.assertEqual(r.submission(self.p,'x\r\ny',['2'])['source'],'x\ny')
    def test_bounds(self):
        self.assertEqual(len(r.submission(self.p,'x'*8192,['x'*512])['source']),8192)
        for source,answers in [('x'*8193,['2']),('é'*4097,['2']),(' ',['2']),('a\x00',['2']),('x',['x'*513]),('x',[]),('x',['2','3']),('x',{'a':'2'}),('x',[None])]:
            with self.subTest(source=source[:5],answers=str(answers)[:20]),self.assertRaises(ValueError):r.submission(self.p,source,answers)
    def test_bad_plan(self):
        for change in [dict(duration=59),dict(duration=7201),dict(appeal_hours=23),dict(appeal_hours=169),dict(maximum=99),dict(language='shell'),dict(judges=[A,A]),dict(arbiter=B),dict(judges=[A]),dict(judges=[1,2]),dict(rubric=[]),dict(outputs=self.args['outputs']*11),dict(rubric=[{'label':'X','points':40},{'label':'x','points':40}]),dict(outputs=[{'prompt':'a','answer':'2','points':True}])]:
            with self.subTest(change=change),self.assertRaises((ValueError,AttributeError)):r.policy(**{**self.args,**change})
    def test_independent_roles(self):
        for actor,role in [(A,'judge'),(B,'judge'),(C,'arbiter')]:r.reviewer(self.p,actor,D,role)
        for actor,entrant,role in [(A,A,'judge'),(D,A,'judge'),(C,D,'judge'),(B,D,'arbiter'),(A,D,'owner')]:
            with self.assertRaises(PermissionError):r.reviewer(self.p,actor,entrant,role)
    def test_deterministic_rubric(self):
        self.assertEqual(r.rubric_score(self.p,[60,20]),[60,20])
        for values in [[61,20],[60,21],[-1,0],[True,2],[1],[],['1',2]]:
            with self.assertRaises(ValueError):r.rubric_score(self.p,values)
    def test_dispute_and_unanimity(self):
        self.assertIsNone(r.resolve(self.p,{A:[50,10]}));self.assertIsNone(r.resolve(self.p,{A:[50,10],B:[49,10]}))
        self.assertEqual(r.resolve(self.p,{A:[50,10],B:[49,10]},[50,12]),[50,12])
        self.assertEqual(r.resolve(self.p,{A:[50,10],B:[50,10]}),[50,10])
        with self.assertRaises(ValueError):r.resolve(self.p,{A:[50,10],B:[50,10]},[50,12])
    def test_same_total_different_criteria_is_dispute(self):
        self.assertIsNone(r.resolve(self.p,{A:[40,20],B:[50,10]}))
    def test_integration_contracts(self):
        def read(n):return (ROOT/n).read_text()
        core=read('backend/accounts/coding_r149.py');d=read('backend/accounts/group_d_r70.py');w=read('backend/accounts/coding_web_r149.py');api=read('backend/accounts/group_d_views_r70.py');guard=read('backend/accounts/assessment_guard_r147.py')
        for needle in ('select_for_update()','svc.lock()','timed._active(c,cid)','checked_submission','source_evidence(review_digest)','appeal_window','rules.resolve','final and until and now<until','Conflicting submission','Entrants cannot judge'):
            self.assertIn(needle,core)
        self.assertIn('coding_points(cid,final=True,as_of=as_of)',d);self.assertIn("or svc.latest('coding_plan',cid)",d);self.assertIn('coding_points(cid).items()',d)
        for needle in ('@csrf_protect','_marker_valid(request)','fresh(request)','code.staff(request.user)','code.review','code.submit','code.start','[:10]'):self.assertIn(needle,w)
        self.assertIn("PREFIX+'coding_attempt'",guard);self.assertIn("coding.submit(u,p['id']",api)
        for path in ('backend/accounts/coding_r149.py','backend/accounts/coding_rules_r149.py','backend/accounts/coding_web_r149.py'):
            import ast
            tree=ast.parse(read(path))
            for node in ast.walk(tree):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Name):self.assertNotIn(node.func.id,('eval','exec','compile','__import__'))
                if isinstance(node,ast.Import):self.assertFalse(any(n.name in ('subprocess','os','socket') for n in node.names))
        html=read('backend/accounts/templates/accounts/coding_review_r149.html');self.assertIn('{{ s.source }}',html);self.assertNotIn('|safe',html);self.assertIn('{% csrf_token %}',html)
        self.assertIn('CodingAttemptR149',read('mobile/lib/screens/sponsored_challenges_r70.dart'));self.assertIn('coding_submit',read('mobile/lib/screens/coding_attempt_r149.dart'))

    def test_exact_receipt_and_deadline(self):
        from datetime import datetime,timedelta,timezone
        now=datetime(2026,12,11,tzinfo=timezone.utc);end=now+timedelta(seconds=60)
        data=r.submission(self.p,'print(2)',['2']);prior={'attempt':10,'plan':2,'identity':'a','digest':r.digest(data),'data':data}
        self.assertTrue(r.receipt_matches(prior,10,2,'a',data,end-timedelta(microseconds=1),end))
        for args in [(10,2,'a',data,end,end),(11,2,'a',data,now,end),(10,3,'a',data,now,end),(10,2,'b',data,now,end),(10,2,'a',r.submission(self.p,'different',['2']),now,end)]:self.assertFalse(r.receipt_matches(prior,*args))
    def test_appeal_exclusive_window(self):
        from datetime import datetime,timedelta,timezone
        reviewed=datetime(2026,12,14,tzinfo=timezone.utc);until=reviewed+timedelta(hours=24)
        self.assertFalse(r.appeal_open(reviewed,until,reviewed-timedelta(microseconds=1)))
        self.assertTrue(r.appeal_open(reviewed,until,reviewed))
        self.assertTrue(r.appeal_open(reviewed,until,until-timedelta(microseconds=1)))
        self.assertFalse(r.appeal_open(reviewed,until,until))

class CodingServicePortable(unittest.TestCase):
    """Exercise real services over an in-memory ledger stand-in (not Django/locking proof)."""
    def setUp(self):
        import sys,importlib.util
        from types import ModuleType,SimpleNamespace
        from unittest.mock import patch
        from datetime import datetime,timedelta,timezone
        self.now=datetime(2026,12,11,tzinfo=timezone.utc);self.start_at=self.now;self.end=self.now+timedelta(hours=1)
        self.rows=[];self.serial=10;self.user=SimpleNamespace(pk=D);self.owner=SimpleNamespace(pk=str(UUID(int=9)));self.j1=SimpleNamespace(pk=A);self.j2=SimpleNamespace(pk=B);self.arbiter=SimpleNamespace(pk=C)
        self.policy=r.policy('Write a function','python',[{'label':'Correctness','points':70}],[{'prompt':'Output?','answer':'2','points':30}],60,24,[A,B],C,100)
        self.p=SimpleNamespace(pk=1,payload={'policy':self.policy,'review_digest':'plan-evidence'})
        self.c=SimpleNamespace(payload={'starts_at':self.start_at.isoformat(),'ends_at':self.end.isoformat(),'state':'approved'})
        self.entryrow=SimpleNamespace(pk=2,payload={'entrant':D,'actor':D},created_at=self.now-timedelta(hours=1))
        self.rows.append(('entrant',self.entryrow))
        class Rows(list):
            def filter(self,**kw):
                def get(row,k):
                    if k=='pk':return row.pk
                    return row.payload.get(k.removeprefix('payload__'))
                return Rows(row for row in self if all(get(row,k)==v for k,v in kw.items()))
            def exclude(self,**kw):return Rows(row for row in self if not any(row.payload.get(k.removeprefix('payload__').removesuffix('__in')) in v for k,v in kw.items()))
            def order_by(self,k):return Rows(sorted(self,key=lambda row:row.pk,reverse=k.startswith('-')))
            def first(self):return self[0] if self else None
            def count(self):return len(self)
            def exists(self):return bool(self)
            def get(self,**kw):
                rows=self.filter(**kw)
                if len(rows)!=1:raise ValueError('Invalid fixture row')
                return rows[0]
        self.Rows=Rows
        def events(kind,cid):return Rows(row for k,row in self.rows if k==kind)
        def one(kind,cid,uid):
            rows=events(kind,cid).filter(payload__entrant=str(uid))
            if len(rows)>1:raise ValueError('Duplicate row')
            return rows.first()
        def append(kind,identity,data,actor):
            self.serial+=1;row=SimpleNamespace(pk=self.serial,payload={**data,'identity':identity,'actor':str(actor.pk)},created_at=self.now);self.rows.append((kind,row));return row
        def latest(kind,identity):return events(kind,'c').filter(payload__identity=identity).order_by('-pk').first()
        def entry(user,cid):return self.c,self.entryrow,str(user.pk),self.p
        def actor_lookup(pk):return SimpleNamespace(pk=pk)
        mods={}
        for n in ('django.db','django.utils','django.utils.dateparse','cwic.finance055k','accounts.campaigns_r64','accounts.group_d_r70','accounts.championship_r101','accounts.business_m09','accounts.models','accounts.championship_prizes_r100'):
            mods[n]=ModuleType(n)
        mods['django.db'].transaction=SimpleNamespace(atomic=lambda f:f)
        mods['django.utils'].timezone=SimpleNamespace(now=lambda:self.now);mods['django.utils.dateparse'].parse_datetime=datetime.fromisoformat
        mods['cwic.finance055k'].source_evidence=lambda digest:None
        mods['accounts.campaigns_r64'].lock=lambda:None;mods['accounts.campaigns_r64'].append=append;mods['accounts.campaigns_r64'].latest=latest;mods['accounts.campaigns_r64'].delivery_ready=lambda *args:True
        mods['accounts.group_d_r70'].campaign=lambda cid:self.c;mods['accounts.group_d_r70'].events=events;mods['accounts.group_d_r70'].enabled=lambda:True;mods['accounts.group_d_r70'].accepting=lambda c:True;mods['accounts.group_d_r70'].funding=lambda c:100;mods['accounts.group_d_r70'].configured=lambda cid:SimpleNamespace(payload={'maximum':100})
        mods['accounts.championship_r101']._active=lambda c,cid:self.now;mods['accounts.championship_r101']._single=one
        mods['accounts.business_m09'].owner=lambda actor:None if str(actor.pk)==str(self.owner.pk) else (_ for _ in ()).throw(PermissionError('Owner only'))
        mods['accounts.models'].StudentUser=SimpleNamespace(objects=SimpleNamespace(select_for_update=lambda:SimpleNamespace(get=actor_lookup)))
        mods['accounts.championship_prizes_r100'].configured_cap=lambda p:0
        spec=importlib.util.spec_from_file_location('accounts._coding_fixture_r149',ROOT/'backend/accounts/coding_r149.py');self.code=importlib.util.module_from_spec(spec)
        # The package may already hold imports from earlier suites. Explicitly patch attributes too.
        import accounts
        with patch.dict(sys.modules,mods),patch.multiple(accounts,create=True,campaigns_r64=mods['accounts.campaigns_r64'],group_d_r70=mods['accounts.group_d_r70'],championship_r101=mods['accounts.championship_r101']):spec.loader.exec_module(self.code)
        self.code.plan=lambda cid:self.p;self.code.entry=entry;self.code.staff=lambda u:u;self.code.active=lambda c,cid:self.now
        # This inherited fixture exercises ordinary coding, not protected integrity.
        integrity=ModuleType('accounts.integrity_r151');integrity.attempt_fields=lambda *args:{};integrity.check_attempt=lambda *args:None
        self.patch=patch.dict(sys.modules,{'accounts.championship_prizes_r100':mods['accounts.championship_prizes_r100'],'accounts.integrity_r151':integrity});self.patch.start();self.addCleanup(self.patch.stop)
        self.integrity_patch=patch.object(accounts,'integrity_r151',integrity,create=True);self.integrity_patch.start();self.addCleanup(self.integrity_patch.stop)
    def test_service_replay_dispute_appeal(self):
        from datetime import timedelta
        c=self.code;a=c.start(self.user,'c');self.assertEqual(a,c.start(self.user,'c'));self.assertNotIn('answer',a['outputs'][0])
        self.now+=timedelta(seconds=59);self.assertTrue(c.submit(self.user,'c',a['attempt'],'print(2)',['2'])['submitted']);s=c.one('coding_submission','c',D)
        self.now+=timedelta(seconds=1);self.assertTrue(c.submit(self.user,'c',a['attempt'],'print(2)',['2'])['submitted'])
        with self.assertRaises(ValueError):c.submit(self.user,'c',a['attempt'],'print(3)',['2'])
        self.now=self.end+timedelta(days=2)
        with self.assertRaises(PermissionError):c.review(self.user,'c',s.pk,s.payload['digest'],[70],'self','self-evidence')
        c.review(self.j1,'c',s.pk,s.payload['digest'],[70],'first','first-evidence')
        with self.assertRaises(ValueError):c.review(self.j1,'c',s.pk,s.payload['digest'],[70],'again','other-evidence')
        c.review(self.j2,'c',s.pk,s.payload['digest'],[50],'second','second-evidence');self.assertEqual(c.points('c'),{})
        with self.assertRaises(ValueError):c.points('c',final=True)
        c.review(self.arbiter,'c',s.pk,s.payload['digest'],[60],'resolution','arbiter-evidence');self.assertEqual(c.points('c'),{D:90});self.assertTrue(c.status('c',D)['can_appeal'])
        a=c.appeal(self.user,'c','recheck')
        with self.assertRaises(ValueError):c.points('c',final=True)
        c.resolve_appeal(self.owner,'c',a.payload['identity'],'reviewed appeal','appeal-evidence',[70])
        self.now+=timedelta(hours=24);self.assertEqual(c.points('c',final=True),{D:100})
