"""Service replay tests using an in-memory event store, not native DB acceptance."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
from types import ModuleType,SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
import importlib.util,sys
import accounts
from accounts import finalist_rules_r153 as rules,integrity_rules_r151 as ir
ROOT=Path(__file__).resolve().parents[1]

class Rows(list):
    def filter(self,**kw):
        def value(r,k):return r.pk if k=='pk' else r.payload.get(k.removeprefix('payload__'))
        return Rows(r for r in self if all(value(r,k)==v for k,v in kw.items()))
    def order_by(self,k):return Rows(sorted(self,key=lambda r:r.pk,reverse=k.startswith('-')))
    def first(self):return self[0] if self else None
    def exists(self):return bool(self)
    def get(self,**kw):
        rows=self.filter(**kw)
        if len(rows)!=1:raise ValueError('Invalid fixture row')
        return rows[0]
    def values_list(self,k,flat=False):return [r.pk if k=='pk' else r.payload[k.removeprefix('payload__')] for r in self]

class FinalistReplay(TestCase):
    def setUp(self):
        self.now=datetime(2026,12,11,tzinfo=timezone.utc);self.rows=[];self.serial=10
        modules={n:ModuleType(n) for n in ('django.db','django.utils','django.utils.dateparse','cwic.finance055k','accounts.campaigns_r64','accounts.group_d_r70','accounts.integrity_r151','accounts.championship_r101','accounts.coding_r149','accounts.business_m09','accounts.models')}
        modules['django.db'].transaction=NS(atomic=lambda f:f);modules['django.utils'].timezone=NS(now=lambda:self.now);modules['django.utils.dateparse'].parse_datetime=datetime.fromisoformat
        modules['cwic.finance055k'].source_evidence=lambda digest:None if digest in {'assignment','supervision','appeal','disqualify','second'} else (_ for _ in ()).throw(ValueError('Invalid evidence'))
        svc=modules['accounts.campaigns_r64'];svc.latest=lambda k,i:self.events(k,'c').filter(payload__identity=i).order_by('-pk').first();svc.lock=lambda:None;svc.require_revision=lambda row,expected:None if (row.pk if row else 0)==expected else (_ for _ in ()).throw(ValueError('Revision'))
        svc.append=lambda kind,identity,data,actor:self.add(kind,{**data,'identity':identity,'actor':str(actor.pk)})
        d=modules['accounts.group_d_r70'];d.events=self.events;d.configured=lambda cid:NS(pk=2,payload={'kind':'activity'});d.campaign=lambda cid:NS(payload={'partner':'sponsor','state':'closed','ends_at':(self.now-timedelta(days=1)).isoformat()});d.adjudication=lambda cid:{'winners':['u'],'board':[{'positive':['u']}]}
        integrity=modules['accounts.integrity_r151'];integrity.is_protected=lambda cid:True;integrity.policy=lambda cid:NS(pk=3,payload={'policy':{'qualification_for':''}});integrity.flagged_entrants=lambda cid:set();integrity.rules=ir;integrity.entry_policy=lambda *args:None;integrity.exclusive=lambda *args:None;integrity.assert_private_prompts=lambda *args:None
        modules['accounts.championship_r101'].plan=lambda cid:None;modules['accounts.coding_r149'].plan=lambda cid:None;modules['accounts.coding_r149'].staff=lambda u:u
        modules['accounts.business_m09'].owner=lambda actor:None if str(actor.pk)=='owner' else (_ for _ in ()).throw(PermissionError())
        modules['accounts.models'].StudentUser=NS(objects=NS(get=lambda pk:NS(pk=pk)))
        spec=importlib.util.spec_from_file_location('accounts._finalist_r154_fixture',ROOT/'backend/accounts/finalist_r153.py');self.f=importlib.util.module_from_spec(spec)
        attrs={n.split('.')[-1]:m for n,m in modules.items() if n.startswith('accounts.') and n.split('.')[-1] in ('campaigns_r64','group_d_r70','integrity_r151','championship_r101','coding_r149')}
        with patch.dict(sys.modules,modules),patch.multiple(accounts,create=True,**attrs):spec.loader.exec_module(self.f)
        self.add('entrant',{'entrant':'u','identity':'entrant','actor':'u'});self.entry=self.rows[0][1]
        self.evidence=self.f.entrant_evidence('c','u')
        self.case=self.make_case();self.s,self.a,self.l,self.v=self.make_verified(self.case)
    def events(self,kind,cid):return Rows(r for k,r in self.rows if k==kind)
    def add(self,kind,payload):
        self.serial+=1;row=NS(pk=self.serial,payload=payload,created_at=self.now);self.rows.append((kind,row));return row
    def make_case(self,previous=0,reviewer='r',appealer='a',identity='case',tasks=None):
        p={'campaign':'c','entrant':'u','entry':self.entry.pk,'configuration':2,'board_digest':rules.digest(self.f.d.adjudication('c')),'reviewer':reviewer,'appeal_reviewer':appealer,'challenge':rules.challenge('activity',tasks or {'evidence':'New activity','reasoning':'Explain method'}),'review_digest':'assignment','duration_seconds':900,'previous_case':previous,'entrant_evidence':self.evidence}
        return self.add(self.f.CASE,{**p,'identity':identity,'actor':'owner','digest':rules.case_digest(p)})
    def make_verified(self,e,passed=True):
        p=e.payload;case=p['identity'];self.now+=timedelta(seconds=1);s=self.add(self.f.START,{'case':case,'entrant':'u','actor':p['reviewer'],'case_digest':p['digest'],'integrity_policy':3,'started_at':self.now.isoformat(),'deadline':(self.now+timedelta(seconds=900)).isoformat()})
        self.now+=timedelta(seconds=1);a=self.add(self.f.ACK,{'case':case,'entrant':'u','actor':'u','start':s.pk,'client_binding':'a'*64})
        self.now+=timedelta(seconds=1);l=self.add(self.f.RELEASE,{'case':case,'entrant':'u','actor':p['reviewer'],'start':s.pk,'ack':a.pk,'case_digest':p['digest']})
        self.now+=timedelta(seconds=1);v=self.add(self.f.DECISION,{'case':case,'entrant':'u','actor':p['reviewer'],'start':s.pk,'ack':a.pk,'release':l.pk,'case_digest':p['digest'],'checks':{'evidence':passed,'reasoning':True},'outcome':'passed' if passed else 'not_passed','supervised':True,'review_digest':'supervision','reason':'Reviewed fresh work','appeal_until':(self.now+timedelta(hours=48)).isoformat()})
        return s,a,l,v
    def finish(self):self.now+=timedelta(hours=49)
    def test_real_assignment_and_fresh_case_binding(self):
        self.rows=[(k,r) for k,r in self.rows if k=='entrant']
        first=self.f.assign(NS(pk='owner'),'c','u','r','a',{'evidence':'Fresh work','reasoning':'Explain work'},'assignment')
        self.assertEqual(first.payload['previous_case'],0)
        _,_,_,v=self.make_verified(first)
        ap=self.add(self.f.APPEAL,{'case':first.payload['identity'],'entrant':'u','actor':'u','decision':v.pk,'reason':'Review requested'})
        resolution=self.add(self.f.RESOLUTION,{'case':first.payload['identity'],'entrant':'u','actor':'a','appeal':ap.pk,'decision':'fresh_verification_required','review_digest':'appeal','reason':'Fresh tasks needed'})
        second=self.f.assign(NS(pk='owner'),'c','u','r2','a2',{'evidence':'Different work','reasoning':'Different explanation'},'assignment')
        self.assertEqual(second.payload['previous_case'],first.pk)
        self.assertEqual(self.f.latest_case('c','u').pk,second.pk)
        resolution.payload['actor']='r'
        with self.assertRaises(ValueError):self.f.latest_case('c','u')

    def test_valid_final_and_hold_until_appeal_boundary(self):
        with self.assertRaises(ValueError):self.f.final_evidence('c',self.f.d.adjudication('c'),self.now)
        self.finish();result=self.f.final_evidence('c',self.f.d.adjudication('c'),self.now)
        self.assertEqual(set(result),{'u'});self.assertEqual(len(result['u']),64)
        self.assertEqual(result,self.f.final_evidence('c',self.f.d.adjudication('c'),self.now))
    def test_tampered_chain(self):
        self.finish()
        for row,key,value in ((self.a,'actor','x'),(self.l,'ack',0),(self.v,'outcome','not_passed'),(self.v,'review_digest','bad'),(self.v,'supervised',False),(self.s,'integrity_policy',0),(self.case,'entrant_evidence','bad')):
            old=row.payload[key];row.payload[key]=value
            with self.assertRaises(ValueError):self.f.final_evidence('c',self.f.d.adjudication('c'),self.now)
            row.payload[key]=old
    def test_appeal_success_requires_fresh_case(self):
        ap=self.add(self.f.APPEAL,{'case':'case','entrant':'u','actor':'u','decision':self.v.pk,'reason':'Review requested'})
        self.add(self.f.RESOLUTION,{'case':'case','entrant':'u','actor':'a','appeal':ap.pk,'decision':'fresh_verification_required','review_digest':'appeal','reason':'Fresh tasks needed'})
        self.finish()
        with self.assertRaises(ValueError):self.f.final_evidence('c',self.f.d.adjudication('c'),self.now)
        second=self.make_case(self.case.pk,'r2','a2','case2',{'evidence':'Different work','reasoning':'Different reasoning'})
        self.make_verified(second);self.finish();self.assertEqual(set(self.f.final_evidence('c',self.f.d.adjudication('c'),self.now)),{'u'})
    def test_flagged_nonwinner_and_unsuccessful_exclusion(self):
        self.finish();self.f.integrity.flagged_entrants=lambda cid:{'other'}
        with self.assertRaises(ValueError):self.f.final_evidence('c',self.f.d.adjudication('c'),self.now)
        self.f.integrity.flagged_entrants=lambda cid:set();self.v.payload['checks']['evidence']=False;self.v.payload['outcome']='not_passed'
        with self.assertRaises(ValueError):self.f.final_evidence('c',self.f.d.adjudication('c'),self.now)
        _,digest=self.f.replay('c',self.case,self.now)
        self.add('disqualification',{'entrant':'u','verification_digest':digest})
        self.assertEqual(set(self.f.final_evidence('c',{'winners':[],'board':[]},self.now)),{'u'})
    def test_orphan_appeal_and_duplicate_decision(self):
        self.finish();self.add(self.f.DECISION,dict(self.v.payload))
        with self.assertRaises(ValueError):self.f.final_evidence('c',self.f.d.adjudication('c'),self.now)

class Signals(TestCase):
    def test_distinctive_wrong_answers(self):
        q=[{'id':str(i),'prompt':f'Q{i}','options':['A','B','C','D'],'correct':0} for i in range(10)]
        self.assertIsNone(ir.distinctive_wrong_signature(q,{str(i):1 for i in range(4)}))
        sig=ir.distinctive_wrong_signature(q,{str(i):1 for i in range(5)})
        self.assertEqual(ir.bounded_rare_matches({str(i):sig if i<2 else str(i) for i in range(10)}),{'0','1'})
        self.assertEqual(ir.bounded_rare_matches({str(i):sig for i in range(20)}),set())
        self.assertEqual(ir.bounded_rare_matches({'a':sig,'b':sig}),set())
