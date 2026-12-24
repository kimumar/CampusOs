"""Timed assessment mode on the existing append-only campaign ledger.
No transfers, payout creation or worker scheduling. All writes share campaign lock.
"""
from uuid import uuid4
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.finance055k import source_evidence
from cwic.models import AcademicUnit
from . import campaigns_r64 as svc
from . import championship_rules_r101 as rules
from .business_m09 import owner
from .campaign_rules_r64 import text


def _d():
    from . import group_d_r70
    return group_d_r70


def plan(cid):
    d=_d();row=svc.latest('timed_plan',cid)
    if row:
        config=d.configured(cid)
        if row.payload['configuration']!=config.pk or rules.digest(row.payload['policy'])!=row.payload['digest']:raise ValueError('Timed assessment binding changed')
        source_evidence(row.payload['review_digest'])
        if rules.bank(**{'raw':row.payload['policy']['questions'],'duration':row.payload['policy']['duration'],'appeal_hours':row.payload['policy']['appeal_hours'],'team_size':row.payload['policy']['team_size'],'config':config.payload})!=row.payload['policy']:raise ValueError('Invalid frozen timed policy')
        variants=row.payload.get('variants')
        if variants is not None:
            from .integrity_rules_r151 import equivalent_forms
            p=row.payload['policy'];forms=equivalent_forms(p['questions'],variants['alternatives'],config.payload,p['duration'],p['appeal_hours'],p['team_size'])
            if rules.digest(forms)!=variants['digest']:raise ValueError('Reviewed variant bank changed')
            source_evidence(variants['review_digest'])
        q=row.payload.get('qualification')
        if q and (q.get('digest')!=rules.digest(q.get('selected')) or not row.payload['policy']['team_size']):raise ValueError('Qualification snapshot changed')
    return row


def qualifying_roster(previous, size):
    d=_d();config=d.configured(previous)
    if config.payload['mode']!='individual':raise ValueError('Individual qualification required')
    final=d.checked_final(previous)
    if not final or final.payload['cancelled']:raise ValueError('Verified individual qualification result required')
    d.require_award_funding(previous,final)
    entrants={e.payload['entrant']:e.payload['unit'] for e in d.events('entrant',previous)}
    units=dict(AcademicUnit.objects.filter(pk__in=set(entrants.values())).values_list('pk','university_id'))
    rows=[]
    for group in final.payload['board']:
        for uid in group['positive']:
            unit=entrants.get(uid);university=units.get(unit)
            if university is None or group['members']!=1:raise ValueError('Invalid individual qualification binding')
            rows.append((uid,str(university),group['numerator'],group['denominator']))
    selected=rules.select_representatives(rows,size)
    return {'campaign':previous,'final':final.pk,'selected':selected,'digest':rules.digest(selected)}


def verify_qualification(p):
    q=p.payload.get('qualification') if p else None
    if q is None:return
    # The historical final is authoritative; do not trust just a self-consistent digest.
    if not isinstance(q,dict) or set(q)!={'campaign','final','selected','digest'} or q['campaign']==p.payload['campaign']:
        raise ValueError('Invalid qualification binding')
    from . import integrity_r151 as integrity
    cid=p.payload['campaign']
    if integrity.is_protected(cid):
        qp=integrity.policy(q['campaign'])
        if not qp or qp.payload['policy']['qualification_for']!=cid:raise ValueError('Qualification is not bound to this protected championship')
    if qualifying_roster(q['campaign'],p.payload['policy']['team_size'])!=q:
        raise ValueError('Qualification final changed')


def qualifies(p,user_id,university):
    q=p.payload.get('qualification') if p else None
    return not q or str(user_id) in q['selected'].get(str(university),[])


@transaction.atomic
def configure(actor,cid,expected,questions,duration,appeal_hours,team_size,review_digest,qualification_campaign='',alternatives=None,variant_review_digest=''):
    d=_d();owner(actor);svc.lock();c=d.campaign(cid);config=d.configured(cid)
    if c.payload['state']!='approved' or timezone.now()>=parse_datetime(c.payload['starts_at']) or d.events('entrant',cid).exists() or d.events('final_result',cid).exists():raise ValueError('Freeze assessment before enrollment')
    if svc.latest('coding_plan',cid):raise ValueError('Coding assessment already configured')
    svc.require_revision(svc.latest('timed_plan',cid),expected);source_evidence(review_digest)
    p=rules.bank(questions,duration,appeal_hours,team_size,config.payload)
    variants=None
    if alternatives is not None:
        from . import integrity_r151 as integrity
        if not integrity.is_protected(cid):raise ValueError('Alternative secure forms are for protected competitions')
        source_evidence(variant_review_digest)
        from .integrity_rules_r151 import equivalent_forms
        forms=equivalent_forms(p['questions'],alternatives,config.payload,duration,appeal_hours,team_size)
        variants={'alternatives':forms[1:],'digest':rules.digest(forms),'review_digest':variant_review_digest}
    from . import integrity_r151 as integrity
    if integrity.is_protected(cid):
        integrity.assert_private_prompts([q['prompt'] for form in [p['questions']]+(variants or {}).get('alternatives',[]) for q in form])
    q=None
    if qualification_campaign:
        if qualification_campaign==cid or config.payload['mode']!='university' or not team_size:raise ValueError('Qualification requires a separate individual round and exact university roster size')
        from . import integrity_r151 as integrity
        if integrity.is_protected(cid):
            qp=integrity.policy(qualification_campaign)
            if not qp or qp.payload['policy']['qualification_for']!=cid:raise ValueError('Protected qualification must be designated before enrollment')
        q=qualifying_roster(qualification_campaign,team_size)
        if len(q['selected'])*team_size>config.payload['limit']:raise ValueError('Finalist roster exceeds competition limit')
    return svc.append('timed_plan',cid,{'campaign':cid,'configuration':config.pk,'policy':p,'digest':rules.digest(p),'review_digest':review_digest,**({'qualification':q} if q else {}),**({'variants':variants} if variants else {})},actor)


def _entry(user,cid):
    from .competition_enrollment_r144 import current_user
    user=current_user(user)
    d=_d();c=d.campaign(cid);m=d.eligible(user,c);uid=str(user.pk)
    e=d.events('entrant',cid).filter(payload__entrant=uid,payload__unit=m.unit_id).first()
    if not e or d.events('disqualification',cid).filter(payload__entrant=uid).exists():raise ValueError('Eligible entrant required')
    p=plan(cid);verify_qualification(p)
    if not qualifies(p,uid,m.unit.university_id):raise ValueError('Not selected for this championship')
    return c,e,uid


def _active(c,cid):
    d=_d();now=timezone.now()
    if not d.enabled() or not d.accepting(c) or not svc.delivery_ready(c.payload,now) or not parse_datetime(c.payload['starts_at'])<=now<parse_datetime(c.payload['ends_at']) or d.events('final_result',cid).exists():raise ValueError('Assessment unavailable')
    d.funding(c)
    return now


def _single(kind,cid,uid):
    rows=list(_d().events(kind,cid).filter(payload__entrant=uid)[:2])
    if len(rows)>1:raise ValueError('Conflicting assessment history')
    return rows[0] if rows else None


def attempt_questions(p,attempt):
    from .integrity_rules_r151 import chosen_form
    base=p.payload['policy']['questions'];variants=p.payload.get('variants')
    if variants and attempt.get('integrity_policy') and 'form_index' not in attempt:raise ValueError('Protected variant binding missing')
    return chosen_form(base,[base]+(variants['alternatives'] if variants else []),attempt)


@transaction.atomic
def start(user,cid,client_binding=''):
    from .models import StudentUser
    svc.lock();user=StudentUser.objects.select_for_update().get(pk=user.pk)
    c,e,uid=_entry(user,cid);now=_active(c,cid);p=plan(cid)
    if not p or _single('timed_result',cid,uid):raise ValueError('No remaining attempt')
    from . import integrity_r151 as integrity
    fields=integrity.attempt_fields(cid,e,client_binding,'timed_attempt',now)
    attempt=_single('timed_attempt',cid,uid)
    if not attempt:
        if rules.deadline(now,parse_datetime(c.payload['ends_at']),p.payload['policy']['duration'])-now < timedelta(seconds=p.payload['policy']['duration']):raise ValueError('Full assessment duration is no longer available')
        form_fields={};questions=p.payload['policy']['questions']
        if fields:
            from secrets import randbelow
            variants=p.payload.get('variants')
            if not variants:raise ValueError('Protected assessment requires reviewed equivalent forms before enrollment')
            forms=[questions]+variants['alternatives'];index=randbelow(len(forms));questions=forms[index]
            form_fields={'form_index':index,'form_digest':rules.digest(questions)}
        nonce=uuid4().hex;end=rules.deadline(now,parse_datetime(c.payload['ends_at']),p.payload['policy']['duration'])
        attempt=svc.append('timed_attempt',nonce,{'campaign':cid,'entrant':uid,'plan':p.pk,'entry':e.pk,'started_at':now.isoformat(),'deadline':end.isoformat(),'transport_map':rules.attempt_mapping(questions),**fields,**form_fields},user)
    a=attempt.payload
    if a['plan']!=p.pk or a['entry']!=e.pk or now>=parse_datetime(a['deadline']):raise ValueError('Attempt expired or binding changed')
    questions=attempt_questions(p,a);mapping=a.get('transport_map')
    if integrity.check_attempt(cid,e,attempt,client_binding):return integrity.present(cid,attempt,questions,now)
    return {'attempt':a['identity'],'deadline':a['deadline'],'server_now':now.isoformat(),'questions':rules.private_presentation(questions,a['identity'],mapping) if mapping is not None else rules.presentation(questions,a['identity'])}


@transaction.atomic
def submit(user,cid,identity,answers,client_binding=''):
    svc.lock();c,e,uid=_entry(user,cid);p=plan(cid);a=_single('timed_attempt',cid,uid)
    if not p or not a or a.payload['identity']!=identity or a.payload['plan']!=p.pk or a.payload['entry']!=e.pk:raise ValueError('Invalid attempt binding')
    from . import integrity_r151 as integrity
    questions=attempt_questions(p,a.payload)
    if integrity.check_attempt(cid,e,a,client_binding):
        # One current question per request. Exact receipt retry is allowed without
        # opening a new question or changing an answer.
        prior=_single('timed_result',cid,uid)
        if prior:
            commits=integrity.receipts(cid,a)
            if isinstance(answers,dict) and len(answers)==1 and any(answers=={x['question']:x['answer']} for x in commits):return {'submitted':True}
            raise ValueError('Attempt already submitted')
        now=_active(c,cid)
        if now>=parse_datetime(a.payload['deadline']):raise ValueError('Invalid or expired attempt')
        integrity.commit(cid,a,questions,answers,now,user)
        current,canonical,index,total=integrity.rules.next_question(questions,a.payload,integrity.receipts(cid,a))
        if index<total:return {'submitted':False,'assessment':integrity.present(cid,a,questions,now)}
        svc.append('timed_result',identity,{'campaign':cid,'entrant':uid,'attempt':a.pk,'plan':p.pk,'answers':canonical,'points':rules.score(questions,canonical),'submitted_at':now.isoformat()},user)
        return {'submitted':True}
    answers=rules.canonical_answers(questions,answers,a.payload.get('transport_map'))
    points=rules.score(p.payload['policy']['questions'],answers)
    prior=_single('timed_result',cid,uid)
    if prior:
        if rules.submission_retry(prior.payload,attempt=a.pk,plan=p.pk,identity=identity,answers=answers,points=points,started=a.created_at,submitted=parse_datetime(prior.payload['submitted_at']),deadline=parse_datetime(a.payload['deadline']),recorded=prior.created_at) and prior.pk>a.pk:
            return {'submitted':True}
        raise ValueError('Conflicting assessment receipt')
    now=_active(c,cid)
    if now>=parse_datetime(a.payload['deadline']):raise ValueError('Invalid or expired attempt')
    svc.append('timed_result',identity,{'campaign':cid,'entrant':uid,'attempt':a.pk,'plan':p.pk,'answers':answers,'points':points,'submitted_at':now.isoformat()},user)
    return {'submitted':True}


def points(cid):
    d=_d();p=plan(cid)
    if not p:return {}
    c=d.campaign(cid);start_at=parse_datetime(c.payload['starts_at']);end_at=parse_datetime(c.payload['ends_at'])
    attempts={};roster={e.payload['entrant']:e for e in d.events('entrant',cid)}
    for a in d.events('timed_attempt',cid).order_by('pk'):
        q=a.payload;u=q['entrant'];e=roster.get(u);start=parse_datetime(q['started_at']);end=parse_datetime(q['deadline'])
        if not e or u in attempts or q['plan']!=p.pk or q['entry']!=e.pk or not start_at<=start<end_at or end!=rules.deadline(start,end_at,p.payload['policy']['duration']) or not start<=a.created_at<end:raise ValueError('Invalid assessment attempt history')
        if 'transport_map' in q:rules.validate_mapping(attempt_questions(p,q),q['transport_map'])
        attempts[u]=a
    result={}
    for r in d.events('timed_result',cid).order_by('pk'):
        q=r.payload;u=q['entrant'];a=attempts.get(u);at=parse_datetime(q['submitted_at'])
        if not a or u in result or r.pk<=a.pk or q['attempt']!=a.pk or q['identity']!=a.payload['identity'] or q['plan']!=p.pk or not a.created_at<=at<parse_datetime(a.payload['deadline']) or not at<=r.created_at or q['points']!=rules.score(attempt_questions(p,a.payload),q['answers']):raise ValueError('Invalid assessment score history')
        if a.payload.get('integrity_policy'):
            from . import integrity_r151 as integrity
            _,canonical,index,total=integrity.rules.next_question(attempt_questions(p,a.payload),a.payload,integrity.receipts(cid,a))
            if index!=total or canonical!=q['answers']:raise ValueError('Protected result differs from committed answer history')
        result[u]=q['points']
    # A protected participant's committed answers survive connection loss or timeout.
    # Do not add or edit any receipt after the deadline. Ordinary attempts retain legacy semantics.
    now=timezone.now()
    for u,a in attempts.items():
        if u not in result and a.payload.get('integrity_policy') and now>=parse_datetime(a.payload['deadline']):
            from . import integrity_r151 as integrity
            value,_,_=integrity.rules.committed_score(attempt_questions(p,a.payload),a.payload,integrity.receipts(cid,a))
            result[u]=value
    return result


@transaction.atomic
def appeal(user,cid,reason):
    d=_d();svc.lock();c,e,uid=_entry(user,cid);p=plan(cid);now=timezone.now();end=parse_datetime(c.payload['ends_at'])
    if not p or not d.enabled() or not end<=now<rules.appeal_deadline(end,p.payload['policy']['appeal_hours']) or d.events('final_result',cid).exists() or _single('timed_appeal',cid,uid):raise ValueError('Appeal unavailable')
    return svc.append('timed_appeal',uuid4().hex,{'campaign':cid,'entrant':uid,'reason':text(reason,400)},user)


@transaction.atomic
def resolve(actor,cid,identity,reason,review_digest):
    d=_d();owner(actor);svc.lock();plan(cid)
    a=svc.latest('timed_appeal',identity)
    if not a or a.payload['campaign']!=cid or svc.latest('timed_appeal_review',identity) or d.events('final_result',cid).exists():raise ValueError('Appeal review unavailable')
    source_evidence(review_digest)
    return svc.append('timed_appeal_review',identity,{'campaign':cid,'appeal':a.pk,'entrant':a.payload['entrant'],'reason':text(reason,400),'review_digest':review_digest},actor)


def final_ready(cid,now):
    d=_d();p=plan(cid)
    if not p:return
    end=parse_datetime(d.campaign(cid).payload['ends_at'])
    if now<rules.appeal_deadline(end,p.payload['policy']['appeal_hours']):raise ValueError('Appeal period still open')
    verify_qualification(p)
    roster=set(d.events('entrant',cid).values_list('payload__entrant',flat=True))
    appeals={a.pk:a for a in d.events('timed_appeal',cid)};seen=set();users=set()
    for a in appeals.values():
        if a.payload['entrant'] not in roster or a.payload['entrant'] in users or not end<=a.created_at<rules.appeal_deadline(end,p.payload['policy']['appeal_hours']):raise ValueError('Invalid appeal history')
        users.add(a.payload['entrant'])
    for r in d.events('timed_appeal_review',cid):
        a=appeals.get(r.payload['appeal'])
        if not a or a.pk in seen or r.pk<=a.pk or r.created_at<a.created_at or r.created_at>now or r.payload['identity']!=a.payload['identity'] or r.payload['entrant']!=a.payload['entrant']:raise ValueError('Invalid appeal review')
        source_evidence(r.payload['review_digest']);seen.add(a.pk)
    if seen!=set(appeals):raise ValueError('Resolve every appeal before finalization')


def student_state(cid,uid):
    d=_d();p=plan(cid)
    if not p:return None
    c=d.campaign(cid);now=timezone.now();end=parse_datetime(c.payload['ends_at']);a=_single('timed_attempt',cid,uid);r=_single('timed_result',cid,uid);appeal_row=_single('timed_appeal',cid,uid)
    full_window=now+timedelta(seconds=p.payload['policy']['duration'])<=end
    expired=bool(a and a.payload.get('integrity_policy') and now>=parse_datetime(a.payload['deadline']) and not r)
    earned=r.payload['points'] if r and now>=end else None
    if expired and now>=end:
        from . import integrity_r151 as integrity
        earned,_,_=integrity.rules.committed_score(attempt_questions(p,a.payload),a.payload,integrity.receipts(cid,a))
    return {'expired_with_committed_answers':expired,'duration_seconds':p.payload['policy']['duration'],'question_count':len(p.payload['policy']['questions']),'team_size':p.payload['policy']['team_size'],'appeal_until':rules.appeal_deadline(end,p.payload['policy']['appeal_hours']).isoformat(),'attempted':bool(a),'submitted':bool(r),'points':earned,'can_start':not r and (full_window if not a else now<parse_datetime(a.payload['deadline'])) and parse_datetime(c.payload['starts_at'])<=now<end,'can_appeal':end<=now<rules.appeal_deadline(end,p.payload['policy']['appeal_hours']) and not appeal_row,'appeal_reviewed':bool(appeal_row and svc.latest('timed_appeal_review',appeal_row.payload['identity']))}
