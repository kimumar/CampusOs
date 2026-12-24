"""Competition coding mode on the shared locked campaign ledger; no execution of source."""
from datetime import timedelta
from uuid import uuid4
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.finance055k import source_evidence
from . import campaigns_r64 as svc, group_d_r70 as d, championship_r101 as timed
from . import coding_rules_r149 as rules
from .business_m09 import owner
from .models import StudentUser
from .campaign_rules_r64 import text


def plan(cid):
    row=svc.latest('coding_plan',cid)
    if not row:return None
    config=d.configured(cid);q=row.payload;p=q['policy']
    if q['campaign']!=cid or q['identity']!=cid or q['configuration']!=config.pk or q['digest']!=rules.digest(p) or rules.policy(**p,maximum=config.payload['maximum'])!=p or timed.plan(cid):raise ValueError('Invalid coding plan binding')
    source_evidence(q['review_digest']);return row


def staff(actor):
    u=StudentUser.objects.get(pk=actor.pk)
    if not u.is_active or not u.is_staff or u.is_superuser or not u.email_verified:raise PermissionError('Active independent staff reviewer required')
    return u

@transaction.atomic
def configure(actor,cid,expected,review_digest,**kwargs):
    owner(actor);svc.lock();c=d.campaign(cid);r=d.configured(cid)
    if c.payload['state']!='approved' or timezone.now()>=parse_datetime(c.payload['starts_at']) or d.events('entrant',cid).exists() or d.events('final_result',cid).exists() or timed.plan(cid):raise ValueError('Freeze coding policy before enrollment')
    svc.require_revision(svc.latest('coding_plan',cid),expected)
    if r.payload['kind'] not in ('digital_skills','innovation','battle_of_universities') or r.payload['limit']>100:raise ValueError('Coding requires an eligible competition with at most 100 entrants')
    p=rules.policy(**kwargs,maximum=r.payload['maximum'])
    for uid in p['judges']+[p['arbiter']]:staff(StudentUser.objects.get(pk=uid))
    source_evidence(review_digest)
    from . import integrity_r151 as integrity
    if integrity.is_protected(cid):integrity.assert_private_prompts([p['prompt']]+[q['prompt'] for q in p['outputs']])
    return svc.append('coding_plan',cid,{'campaign':cid,'configuration':r.pk,'policy':p,'digest':rules.digest(p),'review_digest':review_digest},actor)


def active(c,cid):
    from .championship_prizes_r100 import configured_cap
    now=timed._active(c,cid)
    if d.funding(c)<configured_cap(d.configured(cid).payload):raise ValueError('Insufficient current prize funding')
    return now

def one(kind,cid,uid):return timed._single(kind,cid,str(uid))

def entry(user,cid):
    c,e,uid=timed._entry(user,cid);p=plan(cid)
    if p and uid in p.payload['policy']['judges']+[p.payload['policy']['arbiter']]:raise PermissionError('Assigned reviewers cannot participate')
    if not p:raise ValueError('No coding assessment')
    return c,e,uid,p

@transaction.atomic
def start(user,cid,client_binding=''):
    svc.lock();user=StudentUser.objects.select_for_update().get(pk=user.pk);c,e,uid,p=entry(user,cid);now=active(c,cid)
    if one('coding_submission',cid,uid):raise ValueError('Already submitted')
    a=one('coding_attempt',cid,uid);duration=p.payload['policy']['duration'];end=parse_datetime(c.payload['ends_at'])
    from . import integrity_r151 as integrity
    fields=integrity.attempt_fields(cid,e,client_binding,'coding_attempt',now)
    if not a:
        if now+timedelta(seconds=duration)>end:raise ValueError('Full assessment duration unavailable')
        a=svc.append('coding_attempt',uuid4().hex,{'campaign':cid,'entrant':uid,'entry':e.pk,'plan':p.pk,'started_at':now.isoformat(),'deadline':(now+timedelta(seconds=duration)).isoformat(),**fields},user)
    q=a.payload
    integrity.check_attempt(cid,e,a,client_binding)
    if q['entry']!=e.pk or q['plan']!=p.pk or now>=parse_datetime(q['deadline']):raise ValueError('Expired or changed attempt')
    return {**rules.presentation(p.payload['policy']),'attempt':q['identity'],'deadline':q['deadline'],'server_now':now.isoformat(),**({'protected':True,'watermark':q['identity'][:12],'clipboard_allowed':integrity.clipboard_allowed(cid,uid)} if fields else {})}

@transaction.atomic
def submit(user,cid,identity,source,answers,client_binding=''):
    svc.lock();c,e,uid,p=entry(user,cid);a=one('coding_attempt',cid,uid)
    if not a or a.payload['identity']!=identity or a.payload['plan']!=p.pk or a.payload['entry']!=e.pk:raise ValueError('Invalid attempt binding')
    from . import integrity_r151 as integrity
    integrity.check_attempt(cid,e,a,client_binding)
    data=rules.submission(p.payload['policy'],source,answers);prior=one('coding_submission',cid,uid)
    if prior:
        checked_submission(cid,prior,p)
        if rules.receipt_matches(prior.payload,a.pk,p.pk,identity,data,parse_datetime(prior.payload['submitted_at']),parse_datetime(a.payload['deadline'])):return {'submitted':True}
        raise ValueError('Conflicting submission')
    now=active(c,cid)
    if now>=parse_datetime(a.payload['deadline']):raise ValueError('Expired attempt')
    svc.append('coding_submission',identity,{'campaign':cid,'entrant':uid,'attempt':a.pk,'plan':p.pk,'data':data,'digest':rules.digest(data),'submitted_at':now.isoformat()},user)
    return {'submitted':True}


def checked_submission(cid,s,p):
    q=s.payload;a=one('coding_attempt',cid,q['entrant']);e=one('entrant',cid,q['entrant']);c=d.campaign(cid);start_at=parse_datetime(c.payload['starts_at']);end=parse_datetime(c.payload['ends_at']);at=parse_datetime(q['submitted_at'])
    if not a or not e or q['plan']!=p.pk or q['attempt']!=a.pk or q['identity']!=a.payload['identity'] or a.payload['entry']!=e.pk or a.payload['plan']!=p.pk or q['actor']!=q['entrant'] or a.payload['actor']!=q['entrant']:raise ValueError('Invalid submission identity')
    start=parse_datetime(a.payload['started_at']);deadline=parse_datetime(a.payload['deadline'])
    if not e.pk<a.pk<s.pk or not e.created_at<start_at<=start<=a.created_at<=at<deadline<=end or deadline!=start+timedelta(seconds=p.payload['policy']['duration']) or not at<=s.created_at:raise ValueError('Invalid coding chronology')
    data=rules.submission(p.payload['policy'],q['data']['source'],q['data']['answers'])
    if data!=q['data'] or rules.digest(data)!=q['digest']:raise ValueError('Submission content changed')
    return data


def review_rows(cid,s,p):
    policy=p.payload['policy'];votes={};decision=None;used=set();end=parse_datetime(d.campaign(cid).payload['ends_at']);last=s.pk
    for row in d.events('coding_review',cid).filter(payload__submission=s.pk).order_by('pk')[:4]:
        q=row.payload;actor=q['actor'];role=q['role'];rules.reviewer(policy,actor,s.payload['entrant'],role)
        if d.events('entrant',cid).filter(payload__entrant=actor).exists() or q['campaign']!=cid or q['submission']!=s.pk or q['plan']!=p.pk or q['submission_digest']!=s.payload['digest'] or row.pk<=last or row.created_at<end or q['review_digest'] in used or q['review_digest'] in (s.payload['digest'],p.payload['review_digest']):raise ValueError('Invalid review evidence or chronology')
        source_evidence(q['review_digest']);used.add(q['review_digest']);last=row.pk;text(q['reason'],400);values=rules.rubric_score(policy,q['values'])
        if role=='judge':
            if actor in votes or decision is not None:raise ValueError('Duplicate or late judge')
            votes[actor]=values
        else:
            if decision is not None or len(votes)!=2 or rules.resolve(policy,votes) is not None:raise ValueError('Invalid dispute resolution')
            decision=values
    return votes,decision,used

def appeal_window(cid,s,p,votes,decision):
    if rules.resolve(p.payload['policy'],votes,decision) is None:return None
    last=d.events('coding_review',cid).filter(payload__submission=s.pk).order_by('-pk').first()
    return last.created_at+timedelta(hours=p.payload['policy']['appeal_hours'])

@transaction.atomic
def review(actor,cid,sid,expected,values,reason,review_digest):
    actor=staff(StudentUser.objects.select_for_update().get(pk=actor.pk));svc.lock();p=plan(cid);c=d.campaign(cid)
    if d.events('entrant',cid).filter(payload__entrant=str(actor.pk)).exists():raise PermissionError('Entrants cannot judge')
    if not p or timezone.now()<parse_datetime(c.payload['ends_at']) or c.payload['state'] not in ('approved','paused','closed') or d.events('final_result',cid).exists():raise ValueError('Review unavailable')
    s=d.events('coding_submission',cid).get(pk=sid);checked_submission(cid,s,p);policy=p.payload['policy'];role='arbiter' if str(actor.pk)==policy['arbiter'] else 'judge';rules.reviewer(policy,str(actor.pk),s.payload['entrant'],role)
    votes,decision,used=review_rows(cid,s,p)
    if expected!=s.payload['digest'] or review_digest in used or review_digest in (expected,p.payload['review_digest']):raise ValueError('Stale or reused review evidence')
    if role=='judge' and str(actor.pk) in votes or role=='arbiter' and (len(votes)!=2 or decision is not None or rules.resolve(policy,votes) is not None):raise ValueError('Review already recorded or not ready')
    source_evidence(review_digest);return svc.append('coding_review',uuid4().hex,{'campaign':cid,'submission':sid,'plan':p.pk,'submission_digest':expected,'role':role,'values':rules.rubric_score(policy,values),'reason':text(reason,400),'review_digest':review_digest},actor)


def status(cid,uid):
    p=plan(cid)
    if not p:return None
    c=d.campaign(cid);now=timezone.now();end=parse_datetime(c.payload['ends_at']);a=one('coding_attempt',cid,uid);s=one('coding_submission',cid,uid);appeal=one('coding_appeal',cid,uid);until=None;points=None;feedback=[]
    if s:
        data=checked_submission(cid,s,p);votes,decision,_=review_rows(cid,s,p);until=appeal_window(cid,s,p,votes,decision)
        if until:
            values=rules.resolve(p.payload['policy'],votes,decision)
            if appeal:
                res=svc.latest('coding_appeal_resolution',appeal.payload['identity'])
                if res:values=rules.rubric_score(p.payload['policy'],res.payload['values'])
            points=data['objective']+sum(values)
            feedback=[{'reason':r.payload['reason'],'values':r.payload['values']} for r in d.events('coding_review',cid).filter(payload__submission=s.pk).order_by('pk')[:3]]
            if appeal and res:feedback.append({'reason':res.payload['reason'],'values':res.payload['values']})
    from .championship_prizes_r100 import configured_cap
    can_start=not s and parse_datetime(c.payload['starts_at'])<=now<end and d.enabled() and d.accepting(c) and not d.events('final_result',cid).exists() and svc.delivery_ready(c.payload,now) and d.funding(c)>=configured_cap(d.configured(cid).payload)
    return {'attempted':bool(a),'submitted':bool(s),'can_start':can_start and parse_datetime(c.payload['starts_at'])<=now<end and (now<parse_datetime(a.payload['deadline']) if a else now+timedelta(seconds=p.payload['policy']['duration'])<=end),'can_appeal':bool(s and until and not appeal and rules.appeal_open(until-timedelta(hours=p.payload['policy']['appeal_hours']),until,now) and not d.events('final_result',cid).exists()),'appeal_until':until.isoformat() if until else None,'provisional_points':points,'feedback':feedback,'appealed':bool(appeal),'duration_seconds':p.payload['policy']['duration']}

@transaction.atomic
def appeal(user,cid,reason):
    svc.lock();c,e,uid,p=entry(user,cid);s=one('coding_submission',cid,uid)
    if not d.enabled() or not s or not status(cid,uid)['can_appeal']:raise ValueError('Appeal unavailable')
    return svc.append('coding_appeal',uuid4().hex,{'campaign':cid,'entrant':uid,'submission':s.pk,'reason':text(reason,400)},user)

@transaction.atomic
def resolve_appeal(actor,cid,identity,reason,review_digest,values):
    owner(actor);svc.lock();p=plan(cid);a=svc.latest('coding_appeal',identity)
    if not p or not a or a.payload['campaign']!=cid or svc.latest('coding_appeal_resolution',identity) or d.events('final_result',cid).exists():raise ValueError('Appeal unavailable')
    s=d.events('coding_submission',cid).get(pk=a.payload['submission']);checked_submission(cid,s,p);votes,decision,used=review_rows(cid,s,p)
    if rules.resolve(p.payload['policy'],votes,decision) is None or review_digest in used or review_digest in (s.payload['digest'],p.payload['review_digest']) or str(actor.pk) in p.payload['policy']['judges']+[p.payload['policy']['arbiter']] or d.events('entrant',cid).filter(payload__entrant=str(actor.pk)).exists():raise ValueError('Independent appeal review required')
    source_evidence(review_digest);return svc.append('coding_appeal_resolution',identity,{'campaign':cid,'appeal':a.pk,'submission':s.pk,'values':rules.rubric_score(p.payload['policy'],values),'reason':text(reason,400),'review_digest':review_digest},actor)


def points(cid,final=False,as_of=None):
    p=plan(cid)
    if not p:return {}
    c=d.campaign(cid);end=parse_datetime(c.payload['ends_at']);until=end+timedelta(hours=p.payload['policy']['appeal_hours']);now=as_of or timezone.now()
    if final and now<end:raise ValueError('Coding assessment still open')
    rows=list(d.events('coding_submission',cid)[:101]);out={};seen=set();appeals_seen=set();resolutions_seen=set();policy=p.payload['policy']
    if len(rows)>100:raise ValueError('Coding roster exceeds bound')
    if final:
        attempts=list(d.events('coding_attempt',cid)[:101]);roster={e.payload['entrant']:e for e in d.events('entrant',cid)};uids=set()
        for attempt in attempts:
            q=attempt.payload;uid=q['entrant'];e=roster.get(uid);start=parse_datetime(q['started_at']);deadline=parse_datetime(q['deadline'])
            if uid in uids or not e or q['actor']!=uid or q['plan']!=p.pk or q['entry']!=e.pk or e.pk>=attempt.pk or not parse_datetime(c.payload['starts_at'])<=start<=attempt.created_at<deadline<=end or deadline!=start+timedelta(seconds=policy['duration']):raise ValueError('Invalid coding attempt history')
            uids.add(uid)
        if len(attempts)>100:raise ValueError('Too many attempts')
    for s in rows:
        uid=s.payload['entrant']
        if uid in seen:raise ValueError('Duplicate coding submission')
        seen.add(uid);data=checked_submission(cid,s,p);votes,decision,used=review_rows(cid,s,p);values=rules.resolve(policy,votes,decision);until=appeal_window(cid,s,p,votes,decision)
        if final and until and now<until:raise ValueError('Coding appeal window still open')
        a=one('coding_appeal',cid,uid)
        if a:
            if a.payload['submission']!=s.pk or a.payload['actor']!=uid or not until or not rules.appeal_open(until-timedelta(hours=policy['appeal_hours']),until,a.created_at):raise ValueError('Invalid appeal history')
            appeals_seen.add(a.pk);res=svc.latest('coding_appeal_resolution',a.payload['identity'])
            if res:
                q=res.payload
                if values is None or res.pk<=a.pk or res.created_at<a.created_at or res.created_at>now or q['campaign']!=cid or q['appeal']!=a.pk or q['submission']!=s.pk or d.events('entrant',cid).filter(payload__entrant=q['actor']).exists() or q['actor'] in policy['judges']+[policy['arbiter']] or q['review_digest'] in used or q['review_digest'] in (s.payload['digest'],p.payload['review_digest']):raise ValueError('Invalid appeal resolution')
                source_evidence(q['review_digest']);text(q['reason'],400);values=rules.rubric_score(policy,q['values']);resolutions_seen.add(res.pk)
            elif final:raise ValueError('Resolve coding appeal before finalization')
        if values is None:
            if final:raise ValueError('Complete independent judging before finalization')
        else:out[uid]=data['objective']+sum(values)
    if final and (d.events('coding_appeal',cid).count()!=len(appeals_seen) or d.events('coding_appeal_resolution',cid).count()!=len(resolutions_seen) or d.events('coding_review',cid).exclude(payload__submission__in=[s.pk for s in rows]).exists()):raise ValueError('Orphan coding review history')
    return out
