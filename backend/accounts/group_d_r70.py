"""Group D operational records over the existing locked commercial event store."""
from uuid import uuid4
from datetime import timedelta
from hashlib import sha256
import json
from zoneinfo import ZoneInfo
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import AcademicMembership, DomainEvent, University
from cwic.finance055k import source_evidence
from .business_m09 import owner
from .models import StudentUser
from . import campaigns_r64 as svc
from .group_d_rules_r70 import configuration,ranks,deal,proof,PROOF_BUDGET,checked_proof,score_chain
from .campaign_rules_r64 import text
from .business_rules_m09 import integer
from .championship_prizes_r100 import position_pools, allocate as allocate_rank_prizes, configured_cap, final_allocations
from .merchant_directory_rules_r69 import profile,visible


def verified_partner(user):
    svc.student_account(user);p=svc.partner(user)
    if not p or p.payload['state']!='approved':raise PermissionError('Approved merchant required')
    return p

@transaction.atomic
def listing(user, expected, description, location, contact, university, consent):
    svc.lock();p=verified_partner(user);uid=str(user.pk)
    svc.require_revision(svc.latest('directory_request',uid),expected)
    if consent is not True:raise ValueError('Explicit public consent required')
    if university is not None and not University.objects.filter(pk=university).exists():raise ValueError('Unknown campus')
    return svc.append('directory_request',uid,{**profile(description,location,contact,university,True),'partner_revision':p.pk,'state':'pending'},user)

@transaction.atomic
def withdraw(user):
    svc.lock();uid=str(user.pk)
    # Withdrawal remains available even if the merchant is suspended.
    for kind in ('directory_request','directory'):
        row=svc.latest(kind,uid)
        if row and row.payload.get('state')!='withdrawn':svc.append(kind,uid,{**row.payload,'enabled':False,'state':'withdrawn'},user)

@transaction.atomic
def review_listing(actor,uid,expected,approve):
    owner(actor);svc.lock();r=svc.latest('directory_request',uid);svc.require_revision(r,expected)
    p=svc.latest('partner',uid)
    if not r or r.payload['state']!='pending' or not p or p.payload['state']!='approved' or p.pk!=r.payload['partner_revision'] or not StudentUser.objects.filter(pk=uid,is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists():raise ValueError('Stale request')
    if approve:svc.append('directory',uid,{**r.payload,'enabled':True,'state':'approved','consent_request':r.pk},actor)
    return svc.append('directory_request',uid,{**r.payload,'state':'approved' if approve else 'rejected'},actor)

@transaction.atomic
def submit_deal(user,identity,expected,title,description,terms,ends_at):
    svc.lock();p=verified_partner(user);uid=str(user.pk);identity=identity or uuid4().hex
    if not isinstance(identity,str) or len(identity)!=32 or any(ch not in '0123456789abcdef' for ch in identity):raise ValueError('Invalid offer identity')
    r=svc.latest('deal',identity);svc.require_revision(r,expected)
    d=svc.latest('directory',uid)
    if not d or not d.payload['enabled'] or d.payload.get('state') not in (None,'approved') or d.payload['partner_revision']!=p.pk:raise ValueError('Published listing required')
    if r and r.payload['partner']!=uid:raise PermissionError('Not your offer')
    return svc.append('deal',identity,{**deal(title,description,terms,ends_at,timezone.now()),'partner':uid,'partner_revision':p.pk,'directory_revision':d.pk,'state':'pending'},user)

@transaction.atomic
def review_deal(actor,identity,expected,action):
    owner(actor);svc.lock();r=svc.latest('deal',identity);svc.require_revision(r,expected)
    if not r:raise ValueError('Unknown deal')
    states={('pending','approve'):'approved',('pending','reject'):'rejected',('approved','withdraw'):'withdrawn'}
    state=states.get((r.payload['state'],action))
    if not state:raise ValueError('Invalid review')
    if action=='approve' and not deal_current(r.payload):raise ValueError('Listing changed or offer expired')
    return svc.append('deal',identity,{**r.payload,'state':state},actor)

@transaction.atomic
def withdraw_deal(user,identity,expected):
    svc.lock();r=svc.latest('deal',identity);svc.require_revision(r,expected)
    if not r or r.payload['partner']!=str(user.pk):raise PermissionError('Not your offer')
    return svc.append('deal',identity,{**r.payload,'state':'withdrawn'},user)


def deal_current(d):
    p=svc.latest('partner',d['partner']);l=svc.latest('directory',d['partner'])
    return bool(p and p.payload['state']=='approved' and p.pk==d['partner_revision'] and l and l.pk==d['directory_revision'] and l.payload['enabled'] and l.payload.get('state') in (None,'approved') and parse_datetime(d['ends_at'])>timezone.now() and StudentUser.objects.filter(pk=d['partner'],is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists())


def offers(user,limit=None):
    from .commercial_availability_m27c import enabled
    from .models import StudentProfile
    from .remote_enforcement_m11_r36 import fresh_content_state
    if not enabled('student_deals') or fresh_content_state(user,'connect') is None:return []
    selected=StudentProfile.objects.filter(user_id=user.pk).values_list('selected_university_id',flat=True).first()
    if limit is not None and (type(limit) is not int or not 1<=limit<=40):raise ValueError('Invalid offer limit')
    from cwic.canonical_registry_r177 import equivalence
    campuses=equivalence(selected);out=[]
    for r in svc.rows('deal',limit=500):
        d=r.payload
        if d['state']!='approved' or not deal_current(d):continue
        l=svc.latest('directory',d['partner']);p=svc.latest('partner',d['partner'])
        if not l or not p or l.pk!=d['directory_revision'] or p.pk!=d['partner_revision'] or p.payload['state']!='approved' or not l.payload['enabled']:continue
        if visible(l.payload,p.payload,p.pk,campuses):
            out.append({**{k:d[k] for k in ('title','description','terms','ends_at')},'merchant':p.payload['name'],'contact':l.payload['contact']})
            if limit is not None and len(out)>=limit:break
    if not enabled('student_deals') or fresh_content_state(user,'connect') is None:return []
    if StudentProfile.objects.filter(user_id=user.pk).values_list('selected_university_id',flat=True).first()!=selected:return []
    return out


def events(kind,cid):return DomainEvent.objects.filter(kind=svc.PREFIX+kind,payload__campaign=cid)

def campaign(cid):
    c=svc.latest('campaign',cid)
    if not c or c.payload['terms']['kind']!='challenge':raise ValueError('Challenge campaign required')
    return c


def release_ready():
    from .group_f_r75 import activation_ready
    return activation_ready() and not settings.DEBUG and all(getattr(settings,k,False) for k in ('CW_GROUP_D_RELEASE_ACCEPTED','CWIC_CANDIDATE_ENABLED','CW_OWNER_MFA_REQUIRED','CW_TRUST_REQUIRED','CW_REQUEST_PROOF_REQUIRED','CW_M15_COMMERCIAL_POSTING_ENABLED'))

def enabled():return release_ready() and getattr(settings,'CW_GROUP_D_CHALLENGES_ENABLED',False) is True

def placements_enabled():return release_ready() and getattr(settings,'CW_GROUP_D_PAID_PLACEMENTS_ENABLED',False) is True

def binding(c):
    return sha256(json.dumps({k:c.payload.get(k) for k in ('identity','partner','terms','university','starts_at','ends_at','agreement')},sort_keys=True,separators=(',',':')).encode()).hexdigest()

def accepting(c):
    switch=svc.latest('switch','challenge');partner=svc.latest('partner',c.payload['partner'])
    return c.payload['state']=='approved' and bool(switch and switch.payload['enabled'] and partner and partner.payload['state']=='approved' and StudentUser.objects.filter(pk=c.payload['partner'],is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists())



def eligible(user,c):
    svc.student_account(user)
    from .group_f_r75 import privacy_ready
    if not privacy_ready(user):raise PermissionError("Review current terms and privacy notice before participating")
    m=AcademicMembership.objects.select_related('unit__university','unit__department').filter(user=user,verified=True).first()
    if str(user.pk)==c.payload['partner']:raise PermissionError('Campaign sponsor cannot compete')
    if c.payload.get('agreement'):
        from .models import CommercialAgreementM15
        if CommercialAgreementM15.objects.filter(pk=c.payload['agreement'],lead__appointment__user=user).exists():raise PermissionError('Campaign commercial representative cannot compete')
    if not m or (c.payload.get('university') and m.unit.university_id!=c.payload['university']):raise PermissionError('Verified eligible campus membership required')
    from .league_r105 import round_scope
    scope,_=round_scope(c.payload['identity'])
    if scope is not None and m.unit.university_id not in scope:raise PermissionError('University is outside this championship season')
    return m


def funding(c,final=None):
    if final is not None:
        from .award_rules_r157 import current_reserve
        from .campaign_checkout_r66 import provider_hold
        from .campaign_finance_r65 import summary as direct_summary
        from .ambassador_prize_r68 import summary as reserve_summary
        cid=c.payload['identity'];direct=direct_summary(cid)
        if provider_hold(cid):raise ValueError('Funding held for reconciliation')
        if c.payload.get('agreement'):
            if direct is not None:raise ValueError('Conflicting funding routes')
            _,collected,refunded=svc.funding(c.payload)
            reserve=reserve_summary(cid)
            if not reserve:raise ValueError('Missing restricted prize reserve')
            if refunded and not final_allocations(final.payload):raise ValueError('Noncash competition funding reversed')
            return current_reserve(required=c.payload['terms']['amount_kobo'],collected=collected,fee_refund=refunded,cap=reserve['cap'],funded=reserve['funded'],returned=reserve['returned'],paid=reserve['paid'])
        if not direct or direct['total_kobo']!=c.payload['terms']['amount_kobo']:raise ValueError('Missing funded invoice')
        if direct['fee_refund'] and not final_allocations(final.payload):raise ValueError('Noncash competition funding reversed')
        return current_reserve(required=direct['total_kobo'],collected=direct['collected'],fee_refund=direct['fee_refund'],cap=direct['prize_kobo'],funded=direct['prize_kobo'],returned=direct['prize_refund'],paid=direct['prize_paid'])
    if not svc.funding(c.payload)[0]:raise ValueError('Fully funded campaign required')
    from .campaign_finance_r65 import contract
    from .ambassador_prize_r68 import summary
    if c.payload.get('agreement'):
        reserve=summary(c.payload['identity']);return reserve['cap'] if reserve else 0
    inv=contract(c.payload['identity']);return inv.payload['prize_kobo'] if inv else 0

@transaction.atomic
def configure(actor,cid,expected,*,rules_digest,attested,prize_pools=None,**kwargs):
    owner(actor);svc.lock();c=campaign(cid);r=svc.latest('competition',cid);svc.require_revision(r,expected)
    if c.payload['state']!='approved' or timezone.now()>=parse_datetime(c.payload['starts_at']) or events('entrant',cid).exists() or events('final_result',cid).exists():raise ValueError('Configure before enrollment and start')
    if svc.latest('timed_plan',cid) or svc.latest('coding_plan',cid) or events('integrity_policy_r151',cid).exists():raise ValueError('Assessment or integrity policy already bound to this configuration')
    if events('league_round',cid).exists():raise ValueError('Competition configuration frozen by university season')
    p=configuration(**kwargs)
    if prize_pools is not None:
        p['position_pools']=position_pools(prize_pools)
    if attested is not True:raise ValueError('Independent signed scoring and prize terms review required')
    source_evidence(rules_digest)
    if p['kind']=='academic_consistency_30' and (parse_datetime(c.payload['ends_at'])-parse_datetime(c.payload['starts_at'])!=timedelta(days=30) or p['maximum']%30!=0):raise ValueError('Thirty-day challenge requires exactly 30 days and a total divisible into 30 daily scores')
    if p['mode']=='university' and c.payload.get('university'):raise ValueError('Inter-campus competition cannot target one campus')
    if configured_cap(p)>funding(c):raise ValueError('Configured prizes exceed maximum funded allocation')
    return svc.append('competition',cid,{**p,'campaign':cid,'campaign_revision':c.pk,'binding':binding(c),'rules_digest':rules_digest},actor)


def configured(cid):
    r=svc.latest('competition',cid)
    if not r:raise ValueError('Competition not configured')
    if r.payload['binding']!=binding(campaign(cid)):raise ValueError('Challenge contract terms changed')
    configured_cap(r.payload)
    source_evidence(r.payload['rules_digest'])
    return r

@transaction.atomic
def team(actor,cid,label):
    owner(actor);svc.lock();c=campaign(cid);r=configured(cid)
    if c.payload['state']!='approved' or events('final_result',cid).exists():raise ValueError('Competition unavailable')
    if r.payload['mode']!='team' or timezone.now()>=parse_datetime(c.payload['starts_at']):raise ValueError('Team registration closed')
    label=text(label,100)
    if events('competition_team',cid).count()>=r.payload['limit'] or any(x.payload['label'].casefold()==label.casefold() for x in events('competition_team',cid)):raise ValueError('Team name already used or limit reached')
    return svc.append('competition_team',uuid4().hex,{'campaign':cid,'label':label},actor)

@transaction.atomic
def join(user,cid,team_id='',expected=None,integrity_ack=''):
    from .competition_enrollment_r144 import current_user,options
    from .competition_enrollment_rules_r144 import revision,check_revision
    svc.lock();user=current_user(user);c=campaign(cid);r=configured(cid);m=eligible(user,c);now=timezone.now()
    if events('final_result',cid).exists():raise ValueError('Competition already finalized')
    if not enabled() or not accepting(c) or now>=parse_datetime(c.payload['starts_at']):raise ValueError('Enrollment unavailable')
    if funding(c)<configured_cap(r.payload):raise ValueError('Current funding is below configured prize allocation')
    uid=str(user.pk)
    if events('entrant',cid).filter(payload__entrant=uid).exists():raise ValueError('Already enrolled')
    if events('entrant',cid).count()>=r.payload['limit']:raise ValueError('Roster full')
    mode=r.payload['mode'];group={'individual':uuid4().hex,'department':str(m.unit_id),'university':str(m.unit.university_id)}.get(mode)
    label={'individual':'Entrant '+group[:8] if group else '', 'department':str(m.unit),'university':m.unit.university.name}.get(mode)
    if mode=='team':
        t=svc.latest('competition_team',team_id)
        if not t or t.payload['campaign']!=cid:raise ValueError('Unknown team')
        group=team_id;label=t.payload['label']
    from .championship_r101 import plan,qualifies,verify_qualification
    timed=plan(cid);verify_qualification(timed)
    from .coding_r149 import plan as coding_plan
    coding=coding_plan(cid)
    if coding and uid in coding.payload['policy']['judges']+[coding.payload['policy']['arbiter']]:raise PermissionError('Assigned reviewers cannot enroll')
    if expected is not None:check_revision(expected,revision(c.pk,r.pk,(timed or coding).pk if (timed or coding) else 0))
    if mode!='team' and team_id:raise ValueError('Unexpected team selection')
    if not qualifies(timed,uid,m.unit.university_id):raise ValueError('Not selected for this championship')
    if timed and timed.payload['policy']['team_size'] and events('entrant',cid).filter(payload__group=group).count()>=timed.payload['policy']['team_size']:raise ValueError('Equal-sized team roster full')
    if not options(c,r,m,timed,uid,None,now,True,False)['can_join']:raise ValueError('Enrollment unavailable')
    from .integrity_r151 import require_enrollment
    integrity=require_enrollment(cid,integrity_ack)
    return svc.append('entrant',uuid4().hex,{'campaign':cid,'entrant':uid,'group':group,'label':label,'unit':m.unit_id,**integrity},user)

@transaction.atomic
def submit(user,cid,description,encoded=''):
    from .competition_enrollment_r144 import current_user
    svc.lock();user=current_user(user);c=campaign(cid);r=configured(cid);m=eligible(user,c);uid=str(user.pk);now=timezone.now()
    if not enabled() or not parse_datetime(c.payload['starts_at'])<=now<parse_datetime(c.payload['ends_at']) or not svc.delivery_ready(c.payload,now):raise ValueError('Challenge not active')
    e=events('entrant',cid).filter(payload__entrant=uid,payload__unit=m.unit_id).first()
    if not e or events('final_result',cid).exists() or events('disqualification',cid).filter(payload__entrant=uid).exists():raise ValueError('No eligible enrollment')
    from .championship_r101 import plan
    from .integrity_r151 import entry_policy
    entry_policy(cid,e)
    if plan(cid) or svc.latest('coding_plan',cid):raise ValueError('This challenge uses assessment only')
    data=proof(description,encoded);day=now.astimezone(ZoneInfo('Africa/Lagos')).date().isoformat()
    prior=events('submission',cid).filter(payload__entrant=uid)
    if prior.count()>=100 or sum(x.payload['size'] for x in prior)+data['size']>PROOF_BUDGET:raise ValueError('Submission storage limit reached')
    if events('submission',cid).filter(payload__digest=data['digest']).exists():raise ValueError('Evidence already submitted')
    identity=uuid4().hex
    # Attachment bytes remain in a separate private event, excluded from public projections.
    if data['encoded']:svc.append('competition_proof',identity,{'campaign':cid,'entrant':uid,'encoded':data['encoded'],'digest':data['digest'],'ext':data['ext']},user)
    del data['encoded']
    return svc.append('submission',identity,{'campaign':cid,'entrant':uid,'day':day,**data},user)


def verified_submission(e):
    p=e.payload;blob=svc.latest('competition_proof',p['identity'])
    return checked_proof(p,blob.payload if blob else None)


def scores(cid):
    r=svc.latest('competition',cid)
    revisions=list(events('score',cid).order_by('pk'))
    if not revisions:return {}
    if not r:raise ValueError('Orphan competition score')
    submissions={e.pk:e.payload for e in events('submission',cid)}
    latest=score_chain(submissions,[(e.pk,e.payload) for e in revisions],r.payload['maximum'],r.payload['kind']=='academic_consistency_30')
    by_pk={e.pk:e for e in revisions}
    return {sid:by_pk[pk] for sid,(pk,_) in latest.items()}

@transaction.atomic
def review(actor,cid,submission,expected,points,reason,review_digest='',attested=False):
    owner(actor);svc.lock();r=configured(cid);c=campaign(cid)
    if events('final_result',cid).exists() or c.payload['state'] not in ('approved','closed','paused'):raise ValueError('Review closed')
    if svc.latest('coding_plan',cid):raise ValueError('Use assigned coding judges')
    e=events('submission',cid).get(pk=submission);verified_submission(e);points=integer(points,0,r.payload['maximum']);current=scores(cid);old=current.get(submission);svc.require_revision(old,expected)
    if points:
        if attested is not True or review_digest==e.payload['digest']:raise ValueError('Independent verification and separate review evidence required')
        source_evidence(review_digest)
        if events('disqualification',cid).filter(payload__entrant=e.payload['entrant']).exists():raise ValueError('Disqualified entrant')
    others=[x for pk,x in current.items() if pk!=submission and x.payload['entrant']==e.payload['entrant']]
    if sum(x.payload['points'] for x in others)+points>r.payload['maximum']:raise ValueError('Maximum score exceeded')
    if r.payload['kind']=='academic_consistency_30' and points:
        if points>r.payload['maximum']//30 or any(x.payload['day']==e.payload['day'] and x.payload['points']>0 for x in others):raise ValueError('One independently verified score per Lagos day')
    return svc.append('score',str(submission),{'campaign':cid,'submission':submission,'entrant':e.payload['entrant'],'day':e.payload['day'],'points':points,'reason':text(reason,400),'review_digest':review_digest if points else '', 'supersedes':old.pk if old else 0},actor)

@transaction.atomic
def disqualify(actor,cid,entrant,reason,digest):
    owner(actor);svc.lock();configured(cid)
    if events('final_result',cid).exists() or not events('entrant',cid).filter(payload__entrant=entrant).exists() or events('disqualification',cid).filter(payload__entrant=entrant).exists():raise ValueError('Invalid disqualification')
    source_evidence(digest)
    from . import integrity_r151 as integrity,finalist_r153 as finalist
    fields={}
    if integrity.is_protected(cid):
        e=finalist.latest_case(cid,entrant)
        if not e:raise ValueError('Independent verification and appeal required before protected exclusion')
        outcome,verification=finalist.replay(cid,e,timezone.now())
        if outcome!='not_passed':raise ValueError('Advisory signals alone cannot authorize exclusion')
        fields={'verification_digest':verification}
    return svc.append('disqualification',uuid4().hex,{'campaign':cid,'entrant':entrant,'reason':text(reason,400),'review_digest':digest,**fields},actor)


def standings(cid):
    r=configured(cid);roster={};labels={};points={}
    for e in events('entrant',cid).order_by('pk'):
        if e.payload['entrant'] in roster:raise ValueError('Duplicate competition entrant')
        roster[e.payload['entrant']]=e.payload['group'];labels[e.payload['group']]=e.payload['label']
    excluded=set(events('disqualification',cid).values_list('payload__entrant',flat=True))
    for e in scores(cid).values():
        u=e.payload['entrant']
        if u not in excluded:points[u]=points.get(u,0)+e.payload['points']
    from .championship_r101 import plan,points as timed_points
    if plan(cid):
        if points:raise ValueError('Mixed assessment and proof scores')
        points={u:v for u,v in timed_points(cid).items() if u not in excluded}
    from .coding_r149 import plan as coding_plan,points as coding_points
    if coding_plan(cid):
        if points or events('submission',cid).exists():raise ValueError('Mixed coding and proof scores')
        points={u:v for u,v in coding_points(cid).items() if u not in excluded}
    result=ranks(roster,points,r.payload['minimum'],r.payload['maximum'])
    return [{**x,'label':labels[x['group']]} for x in result]

def adjudication(cid,as_of=None):
    r=configured(cid);c=campaign(cid);reviewed=scores(cid)
    submissions=list(events('submission',cid));
    from .championship_r101 import plan
    from .coding_r149 import plan as coding_plan,points as coding_points
    if coding_plan(cid):coding_points(cid,final=True,as_of=as_of)
    if (plan(cid) or coding_plan(cid)) and (submissions or reviewed):raise ValueError('Mixed assessment and proof history')
    roster=list(events('entrant',cid).order_by('pk'));entrants={e.payload['entrant'] for e in roster}
    from .group_d_rules_r72 import adjudication_history
    adjudication_history(r.payload,parse_datetime(c.payload['starts_at']),parse_datetime(c.payload['ends_at']),[(e.pk,e.created_at,e.payload) for e in roster],[(e.pk,e.created_at,e.payload) for e in submissions],[(e.pk,e.created_at,e.payload) for e in events('score',cid).order_by('pk')])
    if set(reviewed)!={e.pk for e in submissions}:raise ValueError('Review every exact submission first')
    for e in submissions:
        if e.payload['entrant'] not in entrants:raise ValueError('Evidence without enrolled entrant')
        verified_submission(e)
    for row in reviewed.values():
        if row.payload['points']:source_evidence(row.payload['review_digest'])
    for row in events('disqualification',cid):
        if row.payload['entrant'] not in entrants:raise ValueError('Unknown disqualification entrant')
        source_evidence(row.payload['review_digest'])
    board=standings(cid);winners=[u for x in board if x['rank']==1 and x['numerator']>0 for u in x['positive']]
    if r.payload['kind']=='battle_of_universities' and len(board)<2:winners=[]
    result={'campaign':cid,'configuration':r.pk,'board':board,'winners':winners,'cash':r.payload['cash'],'noncash':r.payload['noncash'],'cancelled':False}
    if 'position_pools' in r.payload:
        allocations=allocate_rank_prizes(board,r.payload['position_pools']) if (r.payload['kind']!='battle_of_universities' or len(board)>=2) else {}
        result['cash_allocations']=allocations
        result['winners']=sorted(set(winners)|set(allocations))
    return result


@transaction.atomic
def finalize(actor,cid):
    owner(actor);svc.lock();c=campaign(cid)
    if not enabled() or c.payload['state']!='closed' or timezone.now()<parse_datetime(c.payload['ends_at']) or events('final_result',cid).exists():raise ValueError('Ended closed competition required')
    from .championship_r101 import final_ready
    final_ready(cid,timezone.now())
    result=adjudication(cid);winners=result['winners']
    from .integrity_r151 import require_final
    evidence=require_final(cid,result)
    if evidence is not None:result['integrity_verification']=evidence
    for u in StudentUser.objects.filter(pk__in=winners):
        m=eligible(u,c)
        if not events('entrant',cid).filter(payload__entrant=str(u.pk),payload__unit=m.unit_id).exists():raise ValueError('Winner membership changed; independently review before finalization')
    if StudentUser.objects.filter(pk__in=winners,is_active=True,email_verified=True,is_staff=False,is_superuser=False).count()!=len(winners):raise ValueError('Review ineligible winner accounts before finalization')
    if sum(final_allocations(result).values())>funding(c):raise ValueError('Prize cap exceeded')
    return svc.append('final_result',cid,result,actor)


@transaction.atomic
def cancel(actor,cid,reason,digest):
    owner(actor);svc.lock();c=campaign(cid);r=configured(cid)
    if c.payload['state'] not in ('closed','rejected') or events('final_result',cid).exists():raise ValueError('Close campaign before independently reviewing cancellation')
    source_evidence(digest)
    return svc.append('final_result',cid,{'campaign':cid,'configuration':r.pk,'board':[],'winners':[],'cash':0,'noncash':'','cancelled':True,'reason':text(reason,400),'review_digest':digest},actor)


@transaction.atomic
def hold_final(actor,cid,expected,reason,digest):
    owner(actor);svc.lock();final=svc.latest('final_result',cid)
    svc.require_revision(final,expected)
    from .integrity_r151 import is_protected
    if not final or not is_protected(cid) or events('integrity_final_hold_r154',cid).exists():raise ValueError('Final result hold unavailable')
    source_evidence(digest)
    return svc.append('integrity_final_hold_r154',cid,{'campaign':cid,'final':final.pk,'reason':text(reason,400),'review_digest':digest},actor)


def checked_final(cid):
    rows=list(events('final_result',cid)[:2])
    if not rows:return None
    if len(rows)!=1:raise ValueError('Conflicting final results')
    final=rows[0];p=final.payload;r=configured(cid);c=campaign(cid)
    if events('integrity_final_hold_r154',cid).exists():raise ValueError('Final result held for independent correction')
    if p['configuration']!=r.pk or p['identity']!=cid:raise ValueError('Final result binding changed')
    if p['cancelled']:
        if c.payload['state'] not in ('closed','rejected'):raise ValueError('Cancellation campaign binding conflict')
        if p['board'] or p['winners'] or p['cash'] or p['noncash'] or p.get('cash_allocations'):raise ValueError('Cancelled result cannot authorize awards')
        source_evidence(p['review_digest'])
    else:
        if c.payload['state']!='closed' or final.created_at<parse_datetime(c.payload['ends_at']):raise ValueError('Final result chronology conflict')
        from .championship_r101 import final_ready
        final_ready(cid,final.created_at)
        expected=adjudication(cid,as_of=final.created_at)
        from .integrity_r151 import require_final
        evidence=require_final(cid,expected,final.created_at)
        if evidence is not None:expected['integrity_verification']=evidence
        if any(p.get(k)!=v for k,v in expected.items()) or ('cash_allocations' in p)!=('cash_allocations' in expected):raise ValueError('Final result differs from authoritative adjudication')
    return final


def require_award_funding(cid,final):
    if not final.payload['cancelled'] and sum(final_allocations(final.payload).values())>funding(campaign(cid),final=final):
        raise ValueError('Adjudicated awards exceed current restricted funding')
    # funding() also checks original collection and any unresolved reversal, even for zero-cash awards.
    return final


def awardable_final(cid):
    final=checked_final(cid)
    return require_award_funding(cid,final) if final else None


def display_final(cid):
    """Legacy/held results remain readable, but never authorize awards."""
    try:
        final=checked_final(cid)
        if final:
            try:require_award_funding(cid,final)
            except ValueError:return None,final
        return final,None
    except ValueError:
        from .integrity_r151 import is_protected
        rows=list(events('final_result',cid)[:2])
        if len(rows)!=1 or not is_protected(cid):raise
        row=rows[0]
        if row.payload.get('cancelled') or ('integrity_verification' in row.payload and not events('integrity_final_hold_r154',cid).exists()):raise
        return None,row


def authorize_award(cid,winner,*,cash=None,noncash=None):
    if not enabled():raise ValueError('Sponsored challenge activation disabled')
    final=awardable_final(cid)
    if not final or str(winner) not in final.payload['winners']:raise ValueError('Final verified winner required')
    if cash is not None and (type(cash) is not int or cash<=0 or cash!=final_allocations(final.payload).get(str(winner))):raise ValueError('Cash award differs from adjudicated prize')
    if noncash is not None and (not final.payload['noncash'] or noncash!=final.payload['noncash']):raise ValueError('Noncash award differs from adjudicated prize')


def achievement(cid,entry,final):
    from .award_rules_r157 import certificate
    from .integrity_r151 import is_protected
    return certificate(entry.payload,final.payload,campaign(cid).payload['title'],final.created_at,is_protected(cid))


def committed_cash(cid):
    """Final results reserve prize money even before the finance approval records exist."""
    final=checked_final(cid)
    if final:return sum(final_allocations(final.payload).values())
    r=svc.latest('competition',cid)
    return configured_cap(r.payload) if r else 0


def require_prize_return_ready(cid):
    """Voluntary unused prize returns follow adjudication and all award approvals."""
    if not svc.latest('competition',cid):return
    f=checked_final(cid)
    if not f:raise ValueError('Finalize or independently cancel the competition before returning prize money')
    winners=set(f.payload['winners'])
    cash_winners=set(final_allocations(f.payload))
    if cash_winners:
        from .campaign_finance_r65 import AWARD as DIRECT
        from .ambassador_prize_r68 import AWARD as M15
        kind=M15 if campaign(cid).payload.get('agreement') else DIRECT
        actual=set(DomainEvent.objects.filter(kind=kind,payload__campaign=cid).values_list('payload__winner',flat=True))
        if not cash_winners<=actual:raise ValueError('Approve all adjudicated cash awards before unused reserve return')
    if f.payload['noncash']:
        from .campaign_noncash_r66 import AWARD as NONCASH
        actual=set(DomainEvent.objects.filter(kind=NONCASH,payload__campaign=cid).values_list('payload__winner',flat=True))
        if not winners<=actual:raise ValueError('Approve all adjudicated noncash awards before unused reserve return')
