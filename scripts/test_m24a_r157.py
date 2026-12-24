"""Executable M24A acceptance against actual award, reconciliation, league and history functions.
The fixture store models the existing APIs; native ORM locking, device and bank
acceptance are deliberately not asserted by these tests.
"""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType, SimpleNamespace as N
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID
import importlib.util
import sys
import accounts
import cwic
from accounts.award_rules_r157 import current_reserve, certificate, require_league_contributors
from accounts.championship_rules_r101 import digest
from accounts.championship_prizes_r100 import allocate
from accounts.group_d_rules_r70 import ranks
from accounts import league_rules_r105 as league_rules
from test_m23a_r155 import Q, OuterRef, Subquery, lookup, Rows as BaseRows

ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,11,tzinfo=timezone.utc)
A=str(UUID(int=1));B=str(UUID(int=2));OTHER=str(UUID(int=3))

class Rows(BaseRows):
    def filter(self,*qs,**kw):
        # Finance reconciliation uses a journal reference prefix.
        prefixes={k[:-12]:v for k,v in kw.items() if k.endswith('__startswith')}
        kw={k:v for k,v in kw.items() if not k.endswith('__startswith')}
        source=BaseRows(r for r in self if all(str(lookup(r,k)).startswith(v) for k,v in prefixes.items()))
        result=source.filter(*qs,**kw)
        return Rows(result) if isinstance(result,list) else result
    def order_by(self,key):return Rows(super().order_by(key))
    def select_for_update(self):return self
    def select_related(self,*args):return self
    def prefetch_related(self,*args):return self
    def in_bulk(self,ids=None):return {r.pk:r for r in self if ids is None or r.pk in ids}
    def all(self):return self
    def values_list(self,*keys,flat=False):
        return [lookup(r,keys[0]) if flat else tuple(lookup(r,k) for k in keys) for r in self]
    def aggregate(self,**kwargs):raise AssertionError('Unexpected fixture aggregation')

class Manager:
    def __init__(self,rows,create=None):self.rows=rows;self.creator=create
    def __getattr__(self,k):return getattr(self.rows,k)
    def create(self,**kwargs):return self.creator(**kwargs)

class Rules(TestCase):
    def test_current_reserve_preserves_earned_awards_after_unused_return(self):
        original=dict(required=1000,collected=1000,fee_refund=0,cap=300,funded=300,returned=100,paid=120)
        self.assertEqual(current_reserve(**original),200)
        self.assertEqual(current_reserve(**{**original,'fee_refund':100}),200)
        for diff in ({'collected':999},{'funded':299},{'returned':181},{'paid':201},{'cap':True},{'required':0},{'fee_refund':1001}):
            with self.assertRaises(ValueError):current_reserve(**{**original,**diff})
    def test_protected_certificate_not_issued_to_unverified_positive_entrant(self):
        entry={'campaign':'c','entrant':A,'group':'g','identity':'a'*32}
        result={'campaign':'c','cancelled':False,'board':[{'group':'g','rank':1,'positive':[A,B]}],'winners':[A,B]}
        self.assertIsNone(certificate(entry,result,'Campus Walk',NOW,True))
        self.assertTrue(certificate(entry,result,'Campus Walk',NOW,False)['trophy'])
        result['integrity_verification']={A:'verified'}
        proof=certificate(entry,result,'Campus Walk',NOW,True)
        self.assertEqual(proof['code'],'CW-D-'+'a'*32);self.assertTrue(proof['trophy'])
        self.assertNotIn('integrity_verification',proof);self.assertNotIn('entrant',proof)
        for diff in ({'campaign':'other'},{'cancelled':True},{'board':[]},{'integrity_verification':{}}):
            self.assertIsNone(certificate(entry,{**result,**diff},'Campus Walk',NOW,True))
    def test_rank_tie_lower_position_and_contributor_requirements(self):
        board=ranks({A:'1',B:'1',OTHER:'2'},{A:70,B:90,OTHER:80},1,100)
        prizes=allocate(board,[101,50]);self.assertEqual(sum(prizes.values()),151)
        result={'board':board,'cancelled':False,'integrity_verification':{A:'a',B:'b'}}
        with self.assertRaises(ValueError):require_league_contributors(result)
        result['integrity_verification'][OTHER]='c';require_league_contributors(result)
        require_league_contributors({'cancelled':True})

class RealServices(TestCase):
    def setUp(self):
        self.now=NOW;self.serial=0;self.events=Rows();self.statements=Rows();self.movements=Rows();self.journals=Rows();self.users=Rows();self.provider_held=False;self.review_pending=False;self.protected=True;self.camps={};self.configs={};self.results={};self.proofs={};self.owner=N(pk='owner',is_staff=True,is_superuser=True,is_active=True);self.other=N(pk='other');self.agreement=N(pk=77,signed_at=NOW-timedelta(days=10));self.members=Rows()
        names=('django.conf','django.db','django.db.models','django.utils','django.utils.dateparse','cwic.models','cwic.finance055k','cwic.finance053','cwic.accounting055m','cwic.services','accounts.business_m09','accounts.models','accounts.campaigns_r64','accounts.commercial_collection_m15','accounts.campaign_checkout_r66','accounts.integrity_r151','accounts.championship_r101','accounts.competition_enrollment_r144','accounts.campaign_views_r64','accounts.business_acquisition_m26a')
        mods={n:ModuleType(n) for n in names};self.mods=mods
        mods['django.conf'].settings=N();mods['django.db'].transaction=N(atomic=lambda f:f)
        mods['django.db.models'].Q=Q;mods['django.db.models'].OuterRef=OuterRef;mods['django.db.models'].Subquery=Subquery
        mods['django.utils'].timezone=N(now=lambda:self.now);mods['django.utils.dateparse'].parse_datetime=datetime.fromisoformat
        m=mods['cwic.models'];m.DomainEvent=N(objects=Manager(self.events));m.BankStatementLine=N(objects=Manager(self.statements));m.BankMovement055m=N(objects=Manager(self.movements,self.movement));m.JournalEntry=N(objects=Manager(self.journals));m.FinanceAttachment=N();m.AcademicMembership=N();m.University=N();m.AcademicUnit=N(objects=Manager(self.members))
        mods['cwic.finance055k'].source_evidence=self.source_evidence;mods['cwic.finance053'].check=lambda actor,*a:self.gate(actor)
        mods['cwic.accounting055m'].unmatched=lambda rows:Rows(r for r in rows if not any(m.statement_id==r.pk for m in self.movements))
        mods['cwic.services'].record_event=self.record;mods['cwic.services'].post_journal=self.journal
        mods['accounts.business_m09'].owner=self.gate;mods['accounts.commercial_collection_m15'].gate=self.gate;mods['accounts.commercial_collection_m15'].lock=lambda:None
        mods['accounts.models'].StudentUser=N(objects=Manager(self.users));mods['accounts.models'].CommercialAgreementM15=N(objects=N(get=lambda pk:self.agreement));mods['accounts.models'].CommercialSettlementM15=N()
        svc=mods['accounts.campaigns_r64'];svc.PREFIX='p.';svc.latest=lambda k,i:self.camps.get(i) if k=='campaign' else self.events.filter(kind='p.'+k,payload__identity=i).order_by('-pk').first();svc.lock=lambda:None;svc.funding=lambda p:(True,p['terms']['amount_kobo'],0);svc.require_revision=lambda row,expected:None if (row.pk if row else 0)==expected else (_ for _ in ()).throw(ValueError('Revision'));svc.append=lambda kind,identity,data,actor:self.record(key=f'p.{kind}:{identity}:{self.serial}',kind='p.'+kind,payload={**data,'identity':identity,'actor':str(actor.pk)})
        checkout=mods['accounts.campaign_checkout_r66'];checkout.provider_hold=lambda cid:self.provider_held;checkout.intent=lambda cid:None;checkout.billing=lambda cid:(self.camps[cid],self.f.contract(cid) or N(pk=self.agreement.pk,payload={'route':'m15'}))
        integ=mods['accounts.integrity_r151'];integ.is_protected=lambda cid:self.protected;integ.require_final=self.verification;integ.policy=lambda cid:N(payload={'policy':{'qualification_for':self.qualification_target}}) if self.protected else None
        mods['accounts.championship_r101'].final_ready=lambda cid,now:None
        mods['accounts.competition_enrollment_r144'].current_user=lambda u:u if u.is_active else (_ for _ in ()).throw(PermissionError('Inactive'))
        mods['accounts.campaign_views_r64'].ERRORS=(ValueError,PermissionError,KeyError,TypeError)
        self.acquisition_calls=[]
        mods['accounts.business_acquisition_m26a'].process_campaign_settlement_safely=lambda identity:self.acquisition_calls.append(('settlement',identity))
        mods['accounts.business_acquisition_m26a'].reconcile_campaign_refund_safely=lambda identity:self.acquisition_calls.append(('refund',identity))
        self.qualification_target='championship'
        self.patcher=patch.dict(sys.modules,mods);self.patcher.start();self.addCleanup(self.patcher.stop)
        self.ap=patch.multiple(accounts,create=True,**{n.rsplit('.',1)[1]:v for n,v in mods.items() if n.startswith('accounts.')});self.ap.start();self.addCleanup(self.ap.stop)
        self.loaded=[]
        self.d=self.load('group_d_r70');self.f=self.load('campaign_finance_r65');self.m=self.load('ambassador_prize_r68');self.nc=self.load('campaign_noncash_r66');self.league=self.load('league_r105');self.h=self.load('award_history_r157')
        checkout.billing=lambda cid:(self.camps[cid],self.f.contract(cid) or N(pk=self.agreement.pk,payload={'route':'m15'}))
        self.d.enabled=lambda:True;self.d.campaign=lambda cid:self.camps[cid];self.d.configured=lambda cid:self.configs[cid];self.d.adjudication=lambda cid,as_of=None:deepcopy(self.results[cid]);self.d.binding=lambda c:'binding-'+c.payload['identity']
        self.f.evidence=self.fresh_evidence
        # The M15 and noncash services import evidence() separately.
        self.m.evidence=self.fresh_evidence;self.nc.finance.evidence=self.fresh_evidence
        for uid in (A,B,OTHER):self.users.append(N(pk=uid,is_active=True,email_verified=True,is_staff=False,is_superuser=False))
    def load(self,name):
        # Execute the original source module, not a copied function body.
        spec=importlib.util.spec_from_file_location('accounts._r157_fixture_'+name,ROOT/'backend/accounts'/f'{name}.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        p=patch.object(accounts,name,mod,create=True);p.start();self.addCleanup(p.stop)
        p=patch.dict(sys.modules,{'accounts.'+name:mod});p.start();self.addCleanup(p.stop)
        return mod
    def tick(self):self.now+=timedelta(seconds=1)
    def gate(self,actor):
        if actor is not self.owner:raise PermissionError('Owner required')
    def source_evidence(self,value):
        if not isinstance(value,str) or not value or value=='invalid':raise ValueError('Missing evidence')
    def fresh_evidence(self,value):
        self.source_evidence(value)
        if any(e.payload.get('evidence')==value for e in self.events):raise ValueError('Independent new evidence required')
    def verification(self,cid,result,as_of):
        if not self.protected:return None
        if self.review_pending:raise ValueError('Open integrity appeal')
        return deepcopy(self.proofs[cid])
    def new(self,**kwargs):self.serial+=1;return N(pk=self.serial,**kwargs)
    def record(self,*,key,kind,payload):
        if self.events.filter(key=key).exists():raise ValueError('Duplicate event key')
        row=self.new(key=key,kind=kind,payload=deepcopy(payload),created_at=self.now);self.events.append(row);return row
    def journal(self,reference,occurred_at,description,lines):
        j=self.new(reference=reference,occurred_at=occurred_at,lines=Rows(N(account=a,debit_kobo=b,credit_kobo=c) for a,b,c in lines));self.journals.append(j);return j
    def movement(self,statement,journal,kind,evidence_sha256,reviewed_by):
        m=self.new(statement=statement,statement_id=statement.pk,journal=journal,journal_id=journal.pk,kind=kind,evidence_sha256=evidence_sha256,reviewed_by=reviewed_by);self.movements.append(m);return m
    def statement(self,signed):
        self.tick();s=self.new(signed_kobo=signed,occurred_at=self.now,bank_reference='bank-'+str(self.serial));self.statements.append(s);return s
    def campaign(self,cid='c',m15=False,mode='individual',cash=True):
        c=self.new(payload={'identity':cid,'state':'approved','title':'Competition '+cid,'partner':'sponsor','agreement':77 if m15 else None,'terms':{'amount_kobo':1000,'kind':'challenge'},'starts_at':(self.now-timedelta(days=2)).isoformat(),'ends_at':(self.now-timedelta(days=1)).isoformat()});self.camps[cid]=c
        cfg=self.new(payload={'mode':mode,'maximum':100,'cash':0,'limit':5,'noncash':'Book','position_pools':[120,80] if cash else [1]});self.configs[cid]=cfg
        return c
    def invoice(self,cid='c',cap=300):
        return self.record(key=self.f.PREFIX+'invoice:'+cid,kind=self.f.CONTRACT,payload={'campaign':cid,'total_kobo':1000,'prize_kobo':cap,'evidence':'contract-'+cid,'signed_at':(self.now-timedelta(days=3)).isoformat()})
    def entry(self,cid,uid,group,unit=1):
        return self.mods['accounts.campaigns_r64'].append('entrant',uuidstr(uid),{'campaign':cid,'entrant':uid,'group':group,'unit':unit,'label':'Group '+group},N(pk=uid))
    def final(self,cid='c',*,cash=True,mode='individual',cancelled=False,proof=None):
        c=self.camps[cid];c.payload['state']='closed';cfg=self.configs[cid]
        board=ranks({A:'1',B:'2'},{A:80,B:60},1,100)
        board=[{**r,'label':'Group '+r['group']} for r in board]
        result={'campaign':cid,'configuration':cfg.pk,'board':board,'winners':[A,B] if cash else [A],'cash':0,'noncash':'Book','cancelled':False}
        if cash:result['cash_allocations']={A:120,B:80}
        self.results[cid]=result;self.proofs[cid]=proof if proof is not None else {A:'proofA',B:'proofB'}
        p={**result,'identity':cid,**({'integrity_verification':self.proofs[cid]} if self.protected else {})}
        if cancelled:p={'campaign':cid,'identity':cid,'configuration':cfg.pk,'board':[],'winners':[],'cash':0,'noncash':'','cancelled':True,'reason':'Cancelled','review_digest':'cancel'}
        return self.record(key='final-'+cid,kind='p.final_result',payload=p)
    def direct(self,cid='c',cash=True):
        self.campaign(cid,cash=cash);self.invoice(cid,300 if cash else 0)
        receipt=self.statement(1000);self.f.post(self.owner,cid,'receive','fund-'+cid,statement_id=receipt.pk,reason='Verified collection',attested=True)
        return self.final(cid,cash=cash)
    def test_direct_manual_approval_exact_payment_and_duplicate(self):
        final=self.direct();self.d.authorize_award('c',A,cash=120)
        self.assertEqual(len(self.movements),1) # only the incoming funding
        with self.assertRaises(PermissionError):self.f.approve_award(self.other,'c',A,120,'approval',True)
        with self.assertRaises(ValueError):self.f.approve_award(self.owner,'c',A,119,'approval',True)
        with self.assertRaises(ValueError):self.f.approve_award(self.owner,'c',A,120,'approval',False)
        debit=self.statement(-120)
        with self.assertRaises(ValueError):self.f.post(self.owner,'c','prize','pay',statement_id=debit.pk,winner_id=A,reason='Reviewed payout',attested=True)
        self.tick();self.f.approve_award(self.owner,'c',A,120,'approval',True)
        with self.assertRaises(ValueError):self.f.post(self.owner,'c','prize','old-debit',statement_id=debit.pk,winner_id=A,reason='Reviewed payout',attested=True)
        # Use new independently observed transfer after approval.
        debit=self.statement(-120)
        paid=self.f.post(self.owner,'c','prize','pay',statement_id=debit.pk,winner_id=A,reason='Reviewed payout',attested=True)
        self.assertEqual(self.f.summary('c')['prize_paid'],120)
        replay=self.f.post(self.owner,'c','prize','pay',statement_id=debit.pk,winner_id=A,reason='Reviewed payout',attested=True)
        self.assertEqual(replay.pk,paid.pk)
        another=self.statement(-120)
        with self.assertRaises(ValueError):self.f.post(self.owner,'c','prize','pay2',statement_id=another.pk,winner_id=A,reason='Reviewed payout',attested=True)
        self.assertEqual(self.f.summary('c')['prize_paid'],120);self.assertEqual(len(self.movements),2)
    def test_direct_hold_reversal_legacy_and_wrong_winner(self):
        final=self.direct();e=self.entry('c',A,'1')
        self.assertTrue(self.d.achievement('c',e,self.d.awardable_final('c'))['trophy'])
        for uid,cash in ((OTHER,120),(A,119),(A,True)):
            with self.assertRaises(ValueError):self.d.authorize_award('c',uid,cash=cash)
        self.provider_held=True
        self.assertEqual(self.d.display_final('c'),(None,final))
        with self.assertRaises(ValueError):self.f.approve_award(self.owner,'c',A,120,'approval',True)
        self.provider_held=False;self.review_pending=True
        with self.assertRaises(ValueError):self.d.awardable_final('c')
        self.review_pending=False;self.mods['accounts.campaigns_r64'].append('integrity_final_hold_r154','c',{'campaign':'c','final':final.pk,'reason':'Hold','review_digest':'hold'},self.owner)
        self.assertEqual(self.d.display_final('c'),(None,final));self.assertEqual(self.f.summary('c')['collected'],1000)
    def test_approval_then_unused_return_preserves_prize_gate(self):
        self.direct();self.tick();self.f.approve_award(self.owner,'c',A,120,'approval-a',True);self.tick();self.f.approve_award(self.owner,'c',B,80,'approval-b',True)
        # Actual return path additionally requires noncash approval because Book is configured.
        for uid,ev in [(A,'book-a'),(B,'book-b')]:self.nc.approve(self.owner,'c',uid,'Book',ev,True)
        too_much=self.statement(-101)
        with self.assertRaises(ValueError):self.f.post(self.owner,'c','refund','return-too-much',statement_id=too_much.pk,bucket='prize',reason='Unused reserve',attested=True)
        ret=self.statement(-100);self.f.post(self.owner,'c','refund','return',statement_id=ret.pk,bucket='prize',reason='Unused reserve',attested=True)
        self.d.authorize_award('c',B,cash=80);self.assertEqual(self.f.summary('c')['prize_refund'],100)
        fee=self.statement(-50);self.f.post(self.owner,'c','refund','fee-return',statement_id=fee.pk,bucket='fee',reason='Reviewed fee refund',attested=True)
        # An existing, independently approved cash liability is still funded.
        self.d.authorize_award('c',B,cash=80)
        debit=self.statement(-80);self.f.post(self.owner,'c','prize','pay-b',statement_id=debit.pk,winner_id=B,reason='Reviewed payout',attested=True)
        self.assertEqual(self.f.summary('c')['prize_paid'],80)
    def test_ambassador_funded_reserve_manual_and_historical_readback(self):
        c=self.campaign(m15=True);c.payload['ends_at']=(self.now+timedelta(days=1)).isoformat()
        self.m.declare(self.owner,'c',300,'schedule',True)
        self.assertEqual(self.m.summary('c')['funded'],0) # pre-loop unbound-variable regression
        bank=self.statement(300);self.m.post(self.owner,'c','fund',bank.pk,'fund',True)
        c.payload['ends_at']=(self.now-timedelta(seconds=1)).isoformat();self.final();self.tick()
        with self.assertRaises(ValueError):self.m.approve(self.owner,'c',B,120,'wrong',True)
        old_debit=self.statement(-120);self.tick()
        self.m.approve(self.owner,'c',A,120,'approval',True)
        with self.assertRaises(ValueError):self.m.post(self.owner,'c','pay',old_debit.pk,'old-debit',True,winner=A)
        debit=self.statement(-120);paid=self.m.post(self.owner,'c','pay',debit.pk,'pay',True,winner=A)
        self.assertEqual(self.m.post(self.owner,'c','pay',debit.pk,'pay',True,winner=A).pk,paid.pk)
        duplicate=self.statement(-120)
        with self.assertRaises(ValueError):self.m.post(self.owner,'c','pay',duplicate.pk,'duplicate',True,winner=A)
        self.provider_held=True
        self.assertEqual(self.m.summary('c')['paid'],120) # live hold does not erase bank history
        with self.assertRaises(ValueError):self.m.approve(self.owner,'c',B,80,'approval-b',True)
    def test_noncash_fulfillment_and_cancelled_result(self):
        final=self.direct(cash=False);award=self.nc.approve(self.owner,'c',A,'Book','book',True)
        with self.assertRaises(ValueError):self.nc.approve(self.owner,'c',B,'Book','bad-book',True)
        self.provider_held=True
        with self.assertRaises(ValueError):self.nc.fulfil(self.owner,'c',award.pk,'delivery',True)
        self.provider_held=False
        delivered=self.nc.fulfil(self.owner,'c',award.pk,'delivery',True)
        self.assertEqual(self.nc.fulfil(self.owner,'c',award.pk,'delivery',True).pk,delivered.pk)
        self.campaign('cancelled');self.final('cancelled',cancelled=True)
        self.assertTrue(self.d.awardable_final('cancelled').payload['cancelled'])
        with self.assertRaises(ValueError):self.d.authorize_award('cancelled',A,cash=120)
    def test_history_own_rows_held_and_ordinary_certificate(self):
        final=self.direct();self.entry('c',A,'1');self.entry('c',B,'2');u=self.users.get(pk=A)
        history=self.h.history(u)
        self.assertEqual(len(history['rows']),1);r=history['rows'][0]
        self.assertEqual(r['cash_kobo'],120);self.assertTrue(r['certificate']['trophy']);self.assertNotIn(B,str(r))
        self.provider_held=True;r=self.h.history(u)['rows'][0]
        self.assertEqual((r['state'],r['cash_kobo'],r['certificate']),('held',0,None))
        with self.assertRaises(ValueError):self.h.history(u,501)
        u.is_active=False
        with self.assertRaises(PermissionError):self.h.history(u)
    def test_league_publication_revalidated_after_hold_and_tampering(self):
        final=self.direct();c=self.camps['c'];cfg=self.configs['c'];cfg.payload['mode']='university'
        policy={'title':'League','period':'weekly','rounds':['c'],'universities':[1,2],'names':{'1':'University A','2':'University B'},'starts_at':(self.now-timedelta(days=4)).isoformat(),'ends_at':(self.now-timedelta(days=1)).isoformat(),'bindings':[{'campaign':'c','configuration':cfg.pk,'binding':self.d.binding(c)}]}
        svc=self.mods['accounts.campaigns_r64'];s=svc.append(self.league.KIND,'season',{'policy':policy,'policy_digest':digest(policy),'review_digest':'season evidence'},self.owner)
        svc.append(self.league.ROUND,'round',{'campaign':'c','season':'season','season_revision':s.pk,'policy_digest':s.payload['policy_digest'],'period':'weekly'},self.owner)
        pub=self.league.publish(self.owner,'season',0,'reviewed season');rows,_=self.league.public_rows()
        self.assertEqual(len(rows),1);self.assertTrue(rows[0]['final']);self.assertTrue(rows[0]['table'][0]['champion']);self.assertNotIn('result_bindings',rows[0]);self.assertNotIn(A,str(rows[0]))
        # A self-consistent but changed snapshot is still rejected by reconstructed table.
        before=deepcopy(pub.payload);pub.payload['projection']['table'][0]['score_bp']=1;pub.payload['projection_digest']=digest(pub.payload['projection']);self.assertEqual(self.league.public_rows()[0],[]);pub.payload=before
        self.provider_held=True;self.assertEqual(self.league.public_rows()[0],[]);self.provider_held=False
        self.assertEqual(len(self.league.public_rows()[0]),1)
        svc.append('integrity_final_hold_r154','c',{'campaign':'c','final':final.pk,'reason':'Hold','review_digest':'hold'},self.owner)
        self.assertEqual(self.league.public_rows()[0],[])
    def test_league_requires_every_positive_contributor(self):
        self.direct();self.proofs['c']={A:'proofA'}
        final=self.events.filter(kind='p.final_result').first();final.payload['integrity_verification']={A:'proofA'}
        with self.assertRaises(ValueError):require_league_contributors(self.d.awardable_final('c').payload)
    def test_qualification_current_funding_and_target_binding(self):
        self.direct();self.entry('c',A,'1');self.entry('c',B,'2',unit=2)
        self.members.extend([N(pk=1,university_id=1),N(pk=2,university_id=2)])
        timed=self.load('championship_r101')
        # The fixture has a final without a timed plan. The actual final_ready returns early.
        q=timed.qualifying_roster('c',1);self.assertEqual(q['selected'],{'1':[A],'2':[B]})
        plan=N(payload={'campaign':'championship','qualification':q,'policy':{'team_size':1}})
        timed.verify_qualification(plan);self.qualification_target='other'
        with self.assertRaises(ValueError):timed.verify_qualification(plan)
        self.qualification_target='championship';self.provider_held=True
        with self.assertRaises(ValueError):timed.verify_qualification(plan)


def uuidstr(uid):return UUID(uid).hex

class RenderingWiring(TestCase):
    def test_browser_history_and_league_use_server_projections(self):
        view=(ROOT/'backend/accounts/competition_web_r144.py').read_text();page=(ROOT/'backend/accounts/templates/accounts/competition_r144.html').read_text();history=(ROOT/'backend/accounts/templates/accounts/award_history_r157.html').read_text();league=(ROOT/'backend/accounts/templates/accounts/league_student_r157.html').read_text();mobile=(ROOT/'mobile/lib/screens/sponsored_challenges_r70.dart').read_text();owner=(ROOT/'backend/accounts/group_d_views_r70.py').read_text()
        for token in ("view=='history'","view=='league'",'@student_route','current_user(request.user)'):self.assertIn(token,view)
        self.assertIn('award_history_r157.html',page);self.assertIn('league_student_r157.html',page)
        self.assertIn("item.state == 'held'",history);self.assertIn('item.certificate.code',history);self.assertIn('not payment confirmation',history);self.assertIn('not university-issued',history)
        self.assertIn('season.final and row.champion',league);self.assertIn("cert['trophy']==true",mobile);self.assertIn('d.awardable_final',owner);self.assertIn('d.achievement(cid,entry,final)',owner)
        for body in (history,league):self.assertNotIn('|safe',body);self.assertNotIn('integrity_verification',body);self.assertNotIn('transfer(',body)
    def test_no_new_payment_routes_and_shared_eligibility(self):
        for f in ('campaign_finance_r65.py','ambassador_prize_r68.py','campaign_noncash_r66.py'):
            self.assertIn('authorize_award', (ROOT/'backend/accounts'/f).read_text())
        owner=(ROOT/'backend/accounts/finalist_web_r153.py').read_text();finalist=(ROOT/'backend/accounts/finalist_r153.py').read_text();self.assertIn('f.required_entrants(cid,result)',owner);self.assertIn('required=set(required_entrants(cid,result))',finalist)
        self.assertNotIn('transfer(', (ROOT/'backend/accounts/award_history_r157.py').read_text())

class LeagueFinalistReplay(TestCase):
    def test_existing_finalist_gate_includes_all_league_contributors(self):
        from test_m23a_r154 import FinalistReplay
        f=FinalistReplay(methodName='test_valid_final_and_hold_until_appeal_boundary');f.setUp();self.addCleanup(f.doCleanups)
        f.add('league_round',{'campaign':'c'})
        result={'winners':['u'],'board':[{'positive':['u']},{'positive':['other']}]}
        self.assertEqual(set(f.f.required_entrants('c',result)),{'u','other'})
        f.finish()
        with self.assertRaises(ValueError):f.f.final_evidence('c',result,f.now)
