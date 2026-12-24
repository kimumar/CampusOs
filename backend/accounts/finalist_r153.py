"""Supervised finalist case records and authoritative evidence replay.
No private recordings, identity document collection, new worker or automatic sanctions.
"""
from datetime import timedelta
from uuid import uuid4
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.finance055k import source_evidence
from . import campaigns_r64 as svc,group_d_r70 as d,integrity_r151 as integrity,championship_r101 as timed,coding_r149 as coding,finalist_rules_r153 as rules
from .business_m09 import owner
from .models import StudentUser
from .campaign_rules_r64 import text

CASE='finalist_case_r153'; START='finalist_start_r153'; ACK='finalist_ack_r153'; RELEASE='finalist_release_r153'; DECISION='finalist_decision_r153'; APPEAL='finalist_appeal_r153'; RESOLUTION='finalist_resolution_r153'


def one(kind,cid,case):
    rows=list(d.events(kind,cid).filter(payload__case=case)[:2])
    if len(rows)>1:raise ValueError('Conflicting finalist history')
    return rows[0] if rows else None


def open_competition(cid):
    c=d.campaign(cid)
    if not integrity.is_protected(cid) or c.payload['state']!='closed' or timezone.now()<parse_datetime(c.payload['ends_at']) or d.events('final_result',cid).exists():raise ValueError('Closed protected provisional competition required')
    return c


def excluded_reviewers(cid):
    c=d.campaign(cid);ids={c.payload['partner']}
    ids.update(d.events('entrant',cid).values_list('payload__entrant',flat=True))
    # All prior preliminary reviewers are excluded, not just the judge for this student.
    for kind in ('score','coding_review','coding_adjudication','coding_appeal_resolution','timed_appeal_review'):
        ids.update(d.events(kind,cid).values_list('payload__actor',flat=True))
    p=coding.plan(cid)
    if p:ids.update(p.payload['policy']['judges']+[p.payload['policy']['arbiter']])
    return ids


def mode_prompts(cid):
    p=timed.plan(cid)
    if p:
        forms=[p.payload['policy']['questions']]+(p.payload.get('variants') or {}).get('alternatives',[])
        return 'academic',[q['prompt'] for form in forms for q in form]
    p=coding.plan(cid)
    if p:return 'coding',[p.payload['policy']['prompt']]+[q['prompt'] for q in p.payload['policy']['outputs']]
    return ('innovation' if d.configured(cid).payload['kind']=='innovation' else 'activity'),[]


def get_case(cid,identity):
    e=svc.latest(CASE,identity)
    if not e or e.payload['campaign']!=cid or e.payload['digest']!=rules.case_digest(e.payload):raise ValueError('Invalid finalist case')
    p=e.payload
    if p['configuration']!=d.configured(cid).pk or not d.events('entrant',cid).filter(pk=p['entry'],payload__entrant=p['entrant']).exists():raise ValueError('Finalist binding changed')
    source_evidence(p['review_digest'])
    return e


def assigned(actor,cid,e,role):
    u=coding.staff(actor);uid=str(u.pk)
    if uid!=e.payload[role] or uid in excluded_reviewers(cid):raise PermissionError('Independent assigned reviewer required')
    return u


def required_entrants(cid,result):
    # Every positive league contributor can affect the eventual season champion.
    # The same set is used for assignment, owner queue and authoritative replay.
    return integrity.rules.required_verifications(result,qualification=bool(integrity.policy(cid).payload['policy']['qualification_for']) or d.events('league_round',cid).exists())


@transaction.atomic
def assign(actor,cid,entrant,reviewer,appeal_reviewer,tasks,review_digest,duration_seconds=900):
    owner(actor);svc.lock();open_competition(cid)
    if type(duration_seconds) is not int or not 300<=duration_seconds<=3600:raise ValueError('Supervised duration must be 5–60 minutes')
    entry=d.events('entrant',cid).get(payload__entrant=entrant)
    integrity.entry_policy(cid,entry)
    previous=latest_case(cid,entrant)
    if previous:
        old=previous.payload['identity'];resolution=one(RESOLUTION,cid,old);decision=one(DECISION,cid,old);started=one(START,cid,old)
        fresh=bool(resolution and resolution.payload['decision']=='fresh_verification_required')
        expired=bool(started and not decision and timezone.now()>=parse_datetime(started.payload['deadline']))
        changed=previous.payload['board_digest']!=rules.digest(d.adjudication(cid)) and not decision and not started
        if not (fresh or expired or changed):raise ValueError('Previous case must finish or require fresh verification')
        if fresh and reviewer in (previous.payload['reviewer'],previous.payload['appeal_reviewer']):raise ValueError('Fresh independent supervisor required')
    if d.events('disqualification',cid).filter(payload__entrant=entrant).exists():raise ValueError('Excluded entrant')
    result=d.adjudication(cid)
    required=required_entrants(cid,result)
    if entrant not in required and entrant not in integrity.flagged_entrants(cid):raise ValueError('Prospective verified award, qualification or confidential review required')
    rules.distinct_roles(reviewer,appeal_reviewer,excluded_reviewers(cid))
    for uid in (reviewer,appeal_reviewer):coding.staff(StudentUser.objects.get(pk=uid))
    mode,used_prompts=mode_prompts(cid)
    prior=list(d.events(CASE,cid).values_list('payload__challenge',flat=True)[:1001])
    if len(prior)>1000:raise ValueError('Finalist case capacity exceeded')
    for value in prior:used_prompts.extend(value['tasks'].values())
    challenge=rules.challenge(mode,tasks,used_prompts);integrity.assert_private_prompts(list(challenge['tasks'].values()));source_evidence(review_digest)
    p={'previous_case':previous.pk if previous else 0,'entrant_evidence':entrant_evidence(cid,entrant),'campaign':cid,'entrant':entrant,'entry':entry.pk,'configuration':d.configured(cid).pk,'board_digest':rules.digest(result),'reviewer':reviewer,'appeal_reviewer':appeal_reviewer,'challenge':challenge,'review_digest':review_digest,'duration_seconds':duration_seconds}
    return svc.append(CASE,uuid4().hex,{**p,'digest':rules.case_digest(p)},actor)


@transaction.atomic
def start(actor,cid,identity,expected):
    svc.lock();open_competition(cid);e=get_case(cid,identity);a=assigned(actor,cid,e,'reviewer');svc.require_revision(e,expected)
    if latest_case(cid,e.payload['entrant']).pk!=e.pk or one(START,cid,identity):raise ValueError('Supervised challenge already opened or superseded')
    require_current_evidence(cid,e)
    now=timezone.now();deadline=now+timedelta(seconds=e.payload['duration_seconds'])
    StudentUser.objects.select_for_update().get(pk=e.payload['entrant'])
    integrity.exclusive(e.payload['entrant'],cid,START,now,True)
    return svc.append(START,uuid4().hex,{'campaign':cid,'case':identity,'case_digest':e.payload['digest'],'entrant':e.payload['entrant'],'started_at':now.isoformat(),'deadline':deadline.isoformat(),'integrity_policy':integrity.policy(cid).pk},a)


@transaction.atomic
def acknowledge(user,cid,identity,binding):
    """Current participant confirms supervision. Fresh reauth is required by callers."""
    svc.lock();open_competition(cid);e=get_case(cid,identity)
    from .competition_enrollment_r144 import current_user
    user=current_user(user);uid=str(user.pk)
    if uid!=e.payload['entrant'] or not isinstance(binding,str) or len(binding)!=64:raise PermissionError('Original participant session required')
    s=one(START,cid,identity);now=timezone.now()
    if latest_case(cid,uid).pk!=e.pk or not s or now>=parse_datetime(s.payload['deadline']) or s.payload['case_digest']!=e.payload['digest'] or one(DECISION,cid,identity):raise ValueError('No active supervised challenge')
    prior=one(ACK,cid,identity)
    if prior:
        if prior.payload['client_binding']!=binding:raise PermissionError('Supervised session changed')
        return prior
    return svc.append(ACK,uuid4().hex,{'campaign':cid,'case':identity,'entrant':uid,'start':s.pk,'client_binding':binding},user)


@transaction.atomic
def release(actor,cid,identity,expected):
    svc.lock();open_competition(cid);e=get_case(cid,identity);a=assigned(actor,cid,e,'reviewer');s=one(START,cid,identity);ack=one(ACK,cid,identity)
    svc.require_revision(ack,expected)
    if latest_case(cid,e.payload['entrant']).pk!=e.pk or not s or not ack or ack.payload['start']!=s.pk or ack.payload['actor']!=e.payload['entrant'] or timezone.now()>=parse_datetime(s.payload['deadline']) or one(DECISION,cid,identity):raise ValueError('Supervised reauthentication required')
    prior=one(RELEASE,cid,identity)
    integrity.assert_private_prompts(list(e.payload['challenge']['tasks'].values()))
    if prior:return prior
    return svc.append(RELEASE,uuid4().hex,{'campaign':cid,'case':identity,'entrant':e.payload['entrant'],'ack':ack.pk,'start':s.pk,'case_digest':e.payload['digest']},a)


@transaction.atomic
def decide(actor,cid,identity,expected,checks,reason,review_digest,supervised):
    svc.lock();open_competition(cid);e=get_case(cid,identity);a=assigned(actor,cid,e,'reviewer');s=one(START,cid,identity);ack=one(ACK,cid,identity);released=one(RELEASE,cid,identity)
    svc.require_revision(s,expected)
    if latest_case(cid,e.payload['entrant']).pk!=e.pk or not s or not ack or not released or released.payload['ack']!=ack.pk or released.payload['case_digest']!=e.payload['digest'] or released.payload['actor']!=str(a.pk) or ack.payload['start']!=s.pk or ack.payload['actor']!=e.payload['entrant'] or one(DECISION,cid,identity) or supervised is not True:raise ValueError('Completed supervised verification evidence required')
    if not s.pk<ack.pk<released.pk or not s.created_at<=ack.created_at<=released.created_at<parse_datetime(s.payload['deadline']) or timezone.now()<released.created_at:raise ValueError('Invalid supervised chronology')
    require_current_evidence(cid,e)
    if review_digest==e.payload['review_digest']:raise ValueError('Separate supervision evidence required')
    source_evidence(review_digest)
    outcome=rules.assessment(e.payload,checks)
    return svc.append(DECISION,uuid4().hex,{'campaign':cid,'case':identity,'entrant':e.payload['entrant'],'start':s.pk,'ack':ack.pk,'release':released.pk,'case_digest':e.payload['digest'],'checks':checks,'outcome':outcome,'reason':text(reason,400),'review_digest':review_digest,'supervised':True,'appeal_until':(timezone.now()+timedelta(hours=48)).isoformat()},a)


@transaction.atomic
def appeal(user,cid,identity,reason):
    svc.lock();open_competition(cid);e=get_case(cid,identity)
    from .competition_enrollment_r144 import current_user
    user=current_user(user)
    if str(user.pk)!=e.payload['entrant']:raise PermissionError('Own verification only')
    decision=one(DECISION,cid,identity)
    if not decision or timezone.now()>=parse_datetime(decision.payload['appeal_until']) or one(APPEAL,cid,identity):raise ValueError('Appeal unavailable')
    return svc.append(APPEAL,uuid4().hex,{'campaign':cid,'case':identity,'entrant':str(user.pk),'decision':decision.pk,'reason':text(reason,400)},user)


@transaction.atomic
def resolve(actor,cid,identity,expected,reason,review_digest,decision):
    svc.lock();open_competition(cid);e=get_case(cid,identity);a=assigned(actor,cid,e,'appeal_reviewer')
    appeal_row=one(APPEAL,cid,identity);prior=one(DECISION,cid,identity);svc.require_revision(appeal_row,expected)
    if not appeal_row or not prior or appeal_row.payload['decision']!=prior.pk or one(RESOLUTION,cid,identity) or decision not in ('uphold','fresh_verification_required'):raise ValueError('Independent appeal adjudication required')
    if review_digest in (e.payload['review_digest'],prior.payload['review_digest']):raise ValueError('Separate appeal evidence required')
    source_evidence(review_digest)
    return svc.append(RESOLUTION,uuid4().hex,{'campaign':cid,'case':identity,'entrant':e.payload['entrant'],'appeal':appeal_row.pk,'decision':decision,'reason':text(reason,400),'review_digest':review_digest},a)


def status(cid,uid):
    """Private participant projection; never expose challenge prompts or reviewer identities."""
    if not integrity.is_protected(cid):return None
    e=latest_case(cid,str(uid))
    if not e:return None
    case=e.payload['identity'];s=one(START,cid,case);ack=one(ACK,cid,case);v=one(DECISION,cid,case);a=one(APPEAL,cid,case);r=one(RESOLUTION,cid,case)
    return {'id':case,'protected_window':bool(s and timezone.now()<parse_datetime(s.payload['deadline'])),'state':'appeal_reviewed' if r else 'appeal_pending' if a else v.payload['outcome'] if v else 'supervision_acknowledged' if ack else 'supervision_open' if s else 'scheduled','can_acknowledge':bool(s and not ack and not v and timezone.now()<parse_datetime(s.payload['deadline'])),'reason':v.payload['reason'] if v else '', 'appeal_reason':r.payload['reason'] if r else '', 'can_appeal':bool(v and not a and timezone.now()<parse_datetime(v.payload['appeal_until']))}


def latest_case(cid,uid):
    rows=list(d.events(CASE,cid).filter(payload__entrant=str(uid)).order_by('pk')[:101])
    if len(rows)>100:raise ValueError('Conflicting or excessive finalist history')
    previous=None
    for row in rows:
        e=get_case(cid,row.payload['identity'])
        if e.pk!=row.pk or e.payload.get('previous_case',0)!=(previous.pk if previous else 0):raise ValueError('Invalid finalist case chain')
        if previous:
            old=previous.payload['identity'];r=one(RESOLUTION,cid,old);v=one(DECISION,cid,old);st=one(START,cid,old)
            fresh=bool(r and r.payload['decision']=='fresh_verification_required' and r.pk<e.pk)
            if fresh:
                replay(cid,previous,e.created_at,allow_fresh=True)
            expired=bool(st and not v and parse_datetime(st.payload['deadline'])<=e.created_at)
            changed=not v and not st and previous.payload['board_digest']!=e.payload['board_digest']
            if not (fresh or expired or changed):raise ValueError('Unauthorized finalist replacement')
            if fresh and e.payload['reviewer'] in (previous.payload['reviewer'],previous.payload['appeal_reviewer']):raise ValueError('Conflicted replacement reviewer')
        previous=e
    return previous


def entrant_evidence(cid,uid):
    # Preserve the individual evidence binding when an unrelated entrant is excluded.
    kinds=('entrant','submission','score','timed_attempt','timed_result','protected_answer_r151','coding_attempt','coding_submission','coding_review','coding_appeal_resolution','timed_appeal_review')
    data=[]
    for kind in kinds:
        query=d.events(kind,cid)
        if kind in ('coding_review','coding_appeal_resolution'):
            ids=list(d.events('coding_submission',cid).filter(payload__entrant=uid).values_list('pk',flat=True)[:2]);query=query.filter(payload__submission__in=ids)
        else:query=query.filter(payload__entrant=uid)
        rows=list(query.order_by('pk')[:501])
        if len(rows)>500:raise ValueError('Entrant evidence exceeds review bound')
        data.extend((kind,r.pk,r.created_at.isoformat(),r.payload) for r in rows)
    return rules.digest(data)


def require_current_evidence(cid,e):
    p=e.payload
    if 'entrant_evidence' in p:
        if p['entrant_evidence']!=entrant_evidence(cid,p['entrant']):raise ValueError('Entrant evidence changed; independent review required')
    elif rules.digest(d.adjudication(cid))!=p['board_digest']:raise ValueError('Legacy case provisional result changed')


def replay(cid,e,as_of,*,allow_fresh=False):
    """Reconstruct a terminal outcome from the actual immutable case event chain."""
    p=e.payload;case=p['identity'];uid=p['entrant'];reviewer=p['reviewer'];appealer=p['appeal_reviewer']
    rules.distinct_roles(reviewer,appealer,excluded_reviewers(cid));require_current_evidence(cid,e)
    s=one(START,cid,case);a=one(ACK,cid,case);l=one(RELEASE,cid,case);v=one(DECISION,cid,case);ap=one(APPEAL,cid,case);r=one(RESOLUTION,cid,case)
    if not all((s,a,l,v)):raise ValueError('Incomplete supervised verification')
    for row,actor in ((s,reviewer),(a,uid),(l,reviewer),(v,reviewer)):
        if row.payload['entrant']!=uid or row.payload['actor']!=actor or row.created_at>as_of:raise ValueError('Invalid verification actor or chronology')
    deadline=parse_datetime(s.payload['deadline']);start=parse_datetime(s.payload['started_at']);until=parse_datetime(v.payload['appeal_until'])
    if not e.pk<s.pk<a.pk<l.pk<v.pk or not e.created_at<=start<=s.created_at<=a.created_at<=l.created_at<=v.created_at or not l.created_at<deadline or deadline!=start+timedelta(seconds=p['duration_seconds']):raise ValueError('Invalid verification chronology')
    if s.payload['case_digest']!=p['digest'] or s.payload['integrity_policy']!=integrity.policy(cid).pk or a.payload['start']!=s.pk or len(a.payload['client_binding'])!=64 or l.payload['start']!=s.pk or l.payload['ack']!=a.pk or l.payload['case_digest']!=p['digest'] or v.payload['start']!=s.pk or v.payload['ack']!=a.pk or v.payload['release']!=l.pk or v.payload['case_digest']!=p['digest']:raise ValueError('Verification evidence binding changed')
    if v.payload.get('supervised',True) is not True or v.payload['outcome']!=rules.assessment(p,v.payload['checks']) or v.payload['review_digest']==p['review_digest'] or until<v.created_at or until-v.created_at>timedelta(hours=48):raise ValueError('Verification decision changed')
    source_evidence(v.payload['review_digest']);text(v.payload['reason'],400)
    if as_of<until and not allow_fresh:raise ValueError('Finalist appeal window still open')
    if ap:
        if ap.payload['actor']!=uid or ap.payload['entrant']!=uid or ap.payload['decision']!=v.pk or not v.pk<ap.pk or not v.created_at<=ap.created_at<until:raise ValueError('Invalid appeal record')
        text(ap.payload['reason'],400)
        if not r or r.payload['actor']!=appealer or r.payload['entrant']!=uid or r.payload['appeal']!=ap.pk or not ap.pk<r.pk or not ap.created_at<=r.created_at<=as_of or r.payload['review_digest'] in (p['review_digest'],v.payload['review_digest']):raise ValueError('Unresolved or invalid independent appeal')
        source_evidence(r.payload['review_digest']);text(r.payload['reason'],400)
        if r.payload['decision']!='uphold' and not (allow_fresh and r.payload['decision']=='fresh_verification_required'):raise ValueError('Fresh independent verification required')
    elif r:raise ValueError('Appeal resolution without appeal')
    return v.payload['outcome'],rules.digest([(x.pk,x.payload) for x in (e,s,a,l,v,ap,r) if x])


def final_evidence(cid,result,as_of):
    required=set(required_entrants(cid,result))
    flagged=set(integrity.flagged_entrants(cid))
    excluded=set(d.events('disqualification',cid).values_list('payload__entrant',flat=True))
    evidence={}
    if required & excluded:raise ValueError('Excluded entrant cannot receive an award')
    for entry in d.events('entrant',cid):integrity.entry_policy(cid,entry)
    for uid in sorted(required|flagged|excluded):
        e=latest_case(cid,uid)
        if not e:raise ValueError('Independent finalist or flagged entrant review required')
        outcome,digest=replay(cid,e,as_of)
        if uid in excluded:
            exclusion=d.events('disqualification',cid).get(payload__entrant=uid)
            if outcome!='not_passed' or exclusion.payload.get('verification_digest')!=digest or exclusion.created_at>as_of:raise ValueError('Unverified protected exclusion')
        elif outcome!='passed':raise ValueError('Review unsuccessful verification and select replacement finalist')
        evidence[uid]=digest
    return evidence
