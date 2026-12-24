"""Protected competition checkpoint. Reuse the campaign lock and immutable events.
Incomplete features deliberately do not authorize protected finalization.
"""
from datetime import timedelta
import re
from uuid import uuid4
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.crypto import salted_hmac, constant_time_compare
from cwic.models import DomainEvent
from cwic.finance055k import source_evidence
from . import campaigns_r64 as svc, integrity_rules_r151 as rules
from .business_m09 import owner
from .campaign_rules_r64 import text


def _d():
    from . import group_d_r70
    return group_d_r70


def scope(cid):
    d=_d(); config=d.configured(cid)
    return rules.protected(config.payload,league=d.events('league_round',cid).exists())


def policy(cid):
    d=_d(); rows=list(d.events('integrity_policy_r151',cid)[:2])
    if len(rows)>1:raise ValueError('Conflicting competition integrity policy')
    if not rows:return None
    row=rows[0]; q=row.payload; p=q['policy']; config=d.configured(cid)
    if q['configuration']!=config.pk or rules.digest(p)!=q['digest'] or not rules.protected(config.payload,designated=p['championship'],qualification=bool(p['qualification_for']),league=d.events('league_round',cid).exists()):raise ValueError('Protected competition policy changed')
    source_evidence(q['review_digest'])
    return row


def is_protected(cid):return bool(policy(cid)) or scope(cid)


def prompt_pattern(prompt):
    # Treat whitespace/case variants as the same prompt on both database engines.
    return r"^\s*"+r"\s+".join(re.escape(x) for x in prompt.split())+r"\s*$"


def assert_private_prompts(prompts):
    """A published institutional prompt cannot be reused as unseen protected evidence."""
    from django.db.models import Q
    from .models import InstitutionalQuestionM02 as Question, InstitutionalQuestionEventM02 as Event
    condition=Q()
    for prompt in prompts:condition |= Q(question__iregex=prompt_pattern(prompt))
    if not prompts:return
    if Question.objects.filter(condition,state='published').exists() or Event.objects.filter(action='publish',question_id__in=Question.objects.filter(condition).values('pk')).exists():
        raise ValueError('Protected assessment contains previously published practice content')


def plan_prompts(cid):
    from . import championship_r101 as timed,coding_r149 as coding
    p=timed.plan(cid)
    if p:return [q['prompt'] for form in [p.payload['policy']['questions']]+(p.payload.get('variants') or {}).get('alternatives',[]) for q in form]
    p=coding.plan(cid)
    if p:return [p.payload['policy']['prompt']]+[q['prompt'] for q in p.payload['policy']['outputs']]
    return []


def assert_practice_publishable(prompt):
    # Serialize with competition configuration. Protect future and current rounds.
    from django.db.models import OuterRef,Subquery
    d=_d();now=timezone.now()
    # Bound current challenge records, never unrelated advertising campaigns.
    q=DomainEvent.objects.filter(kind=svc.PREFIX+'campaign')
    newest=q.filter(payload__identity=OuterRef('payload__identity')).order_by('-pk').values('pk')[:1]
    campaigns=list(q.filter(pk=Subquery(newest),payload__terms__kind='challenge',payload__state__in=('approved','active','closed'),payload__ends_at__gt=now.isoformat()).order_by('pk')[:501])
    if len(campaigns)>500:raise ValueError('Review protected competition catalogue before publishing')
    value=' '.join(prompt.casefold().split())
    for c in campaigns:
        q=c.payload;cid=q['identity']
        if q['terms']['kind']!='challenge' or q['state'] not in ('approved','active','closed') or parse_datetime(q['ends_at'])<=now or not svc.latest('competition',cid):continue
        if is_protected(cid) and any(' '.join(x.casefold().split())==value for x in plan_prompts(cid)):raise ValueError('Question reserved for a protected assessment')
    # Finalist tasks remain confidential after the ordinary round deadline.
    # Search only matching task fields, not the full historical event ledger.
    from django.db.models import Q
    from .finalist_rules_r153 import MODES
    condition=Q()
    for key in sorted({k for keys in MODES.values() for k in keys}):
        condition |= Q(**{'payload__challenge__tasks__'+key+'__iregex':prompt_pattern(prompt)})
    cases=DomainEvent.objects.filter(condition,kind=svc.PREFIX+'finalist_case_r153').order_by('pk')[:501]
    if len(cases)>500:raise ValueError('Review protected finalist catalogue before publishing')
    for case in cases:
        cid=case.payload['campaign']
        if is_protected(cid) and not d.events('final_result',cid).exists():raise ValueError('Question reserved for supervised finalist verification')


@transaction.atomic
def configure(actor,cid,*,championship=False,qualification_for='',review_digest):
    d=_d();owner(actor);svc.lock();c=d.campaign(cid); config=d.configured(cid)
    if type(championship) is not bool or not isinstance(qualification_for,str) or len(qualification_for)>100 or qualification_for==cid:raise ValueError('Invalid designation')
    if policy(cid) or d.events('entrant',cid).exists() or d.events('final_result',cid).exists() or c.payload['state']!='approved' or timezone.now()>=parse_datetime(c.payload['starts_at']):raise ValueError('Freeze integrity policy before enrollment')
    if championship and config.payload['mode']!='university':raise ValueError('University championship designation requires university mode')
    if qualification_for:
        target=d.configured(qualification_for)
        if config.payload['mode']!='individual' or target.payload['mode']!='university' or not is_protected(qualification_for):raise ValueError('Protected university qualification target required')
        if parse_datetime(c.payload['ends_at'])>=parse_datetime(d.campaign(qualification_for).payload['starts_at']):raise ValueError('Qualification must precede championship')
    if not rules.protected(config.payload,designated=championship,qualification=bool(qualification_for),league=d.events('league_round',cid).exists()):raise ValueError('Ordinary activities are not subject to additional integrity policy')
    source_evidence(review_digest)
    assert_private_prompts(plan_prompts(cid))
    p={'championship':championship,'qualification_for':qualification_for,'resources':'No outside assistance, AI, answer sharing or impersonation.','navigation':'Sequential questions; committed answers cannot be revisited.','timing':'Original server deadline; no client clock authority.','verification':'Independent supervised verification required; no award on leaderboard alone.','privacy':'No other-app scanning or private clipboard reading. Focus events are advisory, not proof.','appeals':'Existing assessment appeals; protected final held until integrity review completed.','accommodations':'Accessible supervised alternative and clipboard exception require independent review before the round.','clipboard':'Copy/paste restricted on supported protected screens; approved accessibility exceptions are available.','question_timing':'Round deadline only unless a reviewed separate timed policy is configured.'}
    return svc.append('integrity_policy_r151',cid,{'campaign':cid,'configuration':config.pk,'policy':p,'digest':rules.digest(p),'review_digest':review_digest},actor)


def enrollment(cid):
    p=policy(cid)
    protected=is_protected(cid);ready=bool(p) or not protected
    digest=p.payload['digest'] if p else '';details=p.payload['policy'] if p else None
    if protected and ready:
        from .championship_r101 import plan
        from .coding_r149 import plan as coding_plan
        timed=plan(cid);coding=coding_plan(cid);ready=not timed or bool(timed.payload.get('variants'))
        selected=timed or coding
        if selected:
            q=selected.payload['policy'];details={**details,'round_duration':str(q['duration'])+' seconds','round_appeals':str(q['appeal_hours'])+' hours','scoring':'Frozen server-reviewed scoring; maximum '+str(_d().configured(cid).payload['maximum'])+' points.'}
            digest=rules.digest({'integrity':digest,'plan':selected.pk,'plan_digest':selected.payload['digest'],'variants':selected.payload.get('variants',{}).get('digest',''),'rules':details})
    return {'protected':protected,'ready':ready,'digest':digest,'rules':details}


def require_enrollment(cid,ack):
    if not is_protected(cid):return {}
    p=policy(cid)
    frozen=enrollment(cid)
    if not p or not frozen['ready'] or not isinstance(ack,str) or not constant_time_compare(ack,frozen['digest']):raise ValueError('Review and acknowledge frozen protected competition rules')
    from .championship_r101 import plan
    timed=plan(cid)
    if timed and not timed.payload.get('variants'):raise ValueError('Protected timed assessment requires reviewed equivalent forms')
    return {'integrity_policy':p.pk,'integrity_digest':p.payload['digest'],'integrity_ack_digest':frozen['digest']}


def entry_policy(cid,e):
    if not is_protected(cid):return None
    p=policy(cid)
    if not p or e.payload.get('integrity_policy')!=p.pk or e.payload.get('integrity_digest')!=p.payload['digest']:raise ValueError('Protected entrant lacks frozen rule acknowledgement')
    if 'integrity_ack_digest' in e.payload and e.payload['integrity_ack_digest']!=enrollment(cid)['digest']:raise ValueError('Frozen assessment rule acknowledgement changed')
    return p


def client_binding(request):
    """Hash current authenticated session credential, never retain raw credentials."""
    auth=getattr(request,'auth',None)
    value=None
    if hasattr(auth,'get'):
        sid=auth.get('cw_sid'); legacy=auth.get('cw_legacy_sid')
        if sid: value='trusted:'+str(sid)
        elif legacy: value='legacy:'+str(legacy)
    if not value:
        session=getattr(request,'session',None); key=getattr(session,'session_key',None); value='web:'+key if key else None
    if not isinstance(value,str) or not value: return ''
    return salted_hmac('cw.integrity.client.r151',str(request.user.pk)+':'+value,algorithm='sha256').hexdigest()


def require_client(attempt,binding):
    if not isinstance(binding,str) or len(binding)!=64 or not constant_time_compare(attempt.get('client_binding',''),binding):raise PermissionError('Use original protected assessment session; supervised recovery required')


def exclusive(uid,cid,kind,now,protected):
    # All attempt starts share campaign lock. Ordinary starts are not blocked by
    # another ordinary attempt; protected and ordinary cannot overlap each other.
    query=DomainEvent.objects.filter(kind__in=[svc.PREFIX+'timed_attempt',svc.PREFIX+'coding_attempt',svc.PREFIX+'finalist_start_r153'],created_at__gte=now-timedelta(seconds=7260),payload__entrant=uid)
    if not protected:query=query.filter(payload__integrity_policy__isnull=False)
    rows=query.order_by('-pk')[:41]
    for i,row in enumerate(rows):
        if i>=40:
            raise ValueError('Too many recent protected or assessment sessions')
        q=row.payload
        if q['campaign']==cid and row.kind==svc.PREFIX+kind and kind in ('timed_attempt','coding_attempt'):continue
        if protected or q.get('integrity_policy'):
            from .assessment_rules_r147 import active_deadline
            start=parse_datetime(q['started_at']);end=parse_datetime(q['deadline'])
            if start>now or active_deadline(start,end,now):raise ValueError('Another protected assessment session is active')


def attempt_fields(cid,e,binding,kind,now):
    p=entry_policy(cid,e);exclusive(e.payload['entrant'],cid,kind,now,bool(p))
    if not p:return {}
    if not isinstance(binding,str) or len(binding)!=64:raise PermissionError('Authenticated protected session required')
    return {'integrity_policy':p.pk,'integrity_digest':p.payload['digest'],'client_binding':binding}


def check_attempt(cid,e,a,binding):
    p=entry_policy(cid,e)
    if p:
        if a.payload.get('integrity_policy')!=p.pk or a.payload.get('integrity_digest')!=p.payload['digest']:raise ValueError('Protected attempt binding changed')
        require_client({**a.payload,'client_binding':current_binding(cid,a)},binding)
    return p


def receipts(cid,a):
    d=_d();rows=list(d.events('protected_answer_r151',cid).filter(payload__attempt=a.pk).order_by('pk')[:41])
    if len(rows)>40:raise ValueError('Protected answer bound exceeded')
    for r in rows:
        q=r.payload
        if q['entrant']!=a.payload['entrant'] or q['actor']!=q['entrant'] or not a.pk<r.pk or not a.created_at<=r.created_at<parse_datetime(a.payload['deadline']) or q['digest']!=rules.receipt_digest(a.pk,q['question'],q['index'],q['answer']):raise ValueError('Invalid protected answer receipt')
    return [r.payload for r in rows]


def present(cid,a,questions,now):
    current,_,index,total=rules.next_question(questions,a.payload,receipts(cid,a))
    return {'attempt':a.payload['identity'],'deadline':a.payload['deadline'],'server_now':now.isoformat(),'questions':current,'protected':True,'index':index,'total':total,'watermark':a.payload['identity'][:12],'clipboard_allowed':clipboard_allowed(cid,a.payload['entrant'])}


def commit(cid,a,questions,answers,now,user):
    if str(user.pk)!=a.payload['entrant']:raise PermissionError('Own protected attempt required')
    if not parse_datetime(a.payload['started_at'])<=now<parse_datetime(a.payload['deadline']):raise ValueError('Protected answer window expired')
    if not isinstance(answers,dict) or len(answers)!=1:raise ValueError('Submit one current protected question')
    token,answer=next(iter(answers.items()));prior=receipts(cid,a)
    current,_,index,_=rules.next_question(questions,a.payload,prior)
    for r in prior:
        if r['question']==token:
            if r['answer']!=answer:raise ValueError('Previously committed answer cannot change')
            return  # exact replay cannot advance twice
    if not current or token!=current[0]['id']:raise ValueError('Only current question is available')
    if answer is not None:
        rules.canonical_answers(questions,{token:answer},a.payload['transport_map'])
    svc.append('protected_answer_r151',uuid4().hex,{'campaign':cid,'entrant':a.payload['entrant'],'attempt':a.pk,'question':token,'index':index,'answer':answer,'digest':rules.receipt_digest(a.pk,token,index,answer)},user)


def require_final(cid,result,as_of=None):
    if not is_protected(cid):return None
    if not policy(cid):raise ValueError('Legacy protected competition requires reviewed policy before award')
    from .finalist_r153 import final_evidence
    return final_evidence(cid,result,as_of or timezone.now())


@transaction.atomic
def advisory(user,cid,attempt_identity,kind,event_id,binding):
    """Untrusted, best-effort events; neither absence nor presence proves cheating.
    Reuse the shared writer lock and per-attempt binding. No added worker/store.
    """
    d=_d();svc.lock()
    kind,event_id=rules.advisory_event(kind,event_id)
    from .competition_enrollment_r144 import current_user
    user=current_user(user)
    uid=str(user.pk)
    if not user.is_active or not user.email_verified or user.is_staff or user.is_superuser or not is_protected(cid):raise PermissionError('Protected participant required')
    e=d.events('entrant',cid).get(payload__entrant=uid)
    attempts=list(DomainEvent.objects.filter(kind__in=[svc.PREFIX+'timed_attempt',svc.PREFIX+'coding_attempt'],payload__campaign=cid,payload__entrant=uid,payload__identity=attempt_identity)[:2])
    if len(attempts)!=1:raise ValueError('Unknown attempt')
    a=attempts[0];check_attempt(cid,e,a,binding)
    if timezone.now()>=parse_datetime(a.payload['deadline']) or d.events('final_result',cid).exists():return {'recorded':False}
    rows=list(d.events('integrity_advisory_r153',cid).filter(payload__attempt=a.pk).order_by('pk')[:rules.ADVISORY_LIMIT+1])
    if len(rows)>rules.ADVISORY_LIMIT:raise ValueError('Advisory bound exceeded')
    for row in rows:
        if row.payload['event_id']==event_id:
            if row.payload['event']!=kind:raise ValueError('Conflicting event replay')
            return {'recorded':True}
    if len(rows)==rules.ADVISORY_LIMIT:return {'recorded':False}
    if rows and timezone.now()-rows[-1].created_at<timedelta(seconds=1):return {'recorded':False}
    svc.append('integrity_advisory_r153',uuid4().hex,{'campaign':cid,'entrant':uid,'attempt':a.pk,'event':kind,'event_id':event_id},user)
    return {'recorded':True}


def advisory_review(cid,a):
    d=_d(); rows=list(d.events('integrity_advisory_r153',cid).filter(payload__attempt=a.pk).order_by('pk')[:rules.ADVISORY_LIMIT+1])
    for row in rows:
        p=row.payload
        if p['entrant']!=a.payload['entrant'] or p['actor']!=p['entrant'] or not a.pk<row.pk or not a.created_at<=row.created_at<parse_datetime(a.payload['deadline']):raise ValueError('Invalid advisory record binding')
    return rules.advisory_signals([row.payload for row in rows])


def risk_map(cid):
    """Bounded batch analysis. No repeated roster scan per entrant or device fingerprint."""
    from collections import defaultdict,Counter
    from . import championship_r101 as timed,coding_r149 as coding
    d=_d();out=defaultdict(list);uids=list(d.events('entrant',cid).values_list('payload__entrant',flat=True)[:1001])
    if len(uids)>1000 or len(set(uids))!=len(uids):raise ValueError('Invalid integrity roster')
    uidset=set(uids);attempts={};commits=defaultdict(list);events=defaultdict(list);signatures={}
    for kind in ('timed_attempt','coding_attempt'):
        for a in d.events(kind,cid).order_by('pk')[:1001]:
            uid=a.payload['entrant']
            if uid not in uidset or uid in attempts:raise ValueError('Conflicting integrity attempt')
            attempts[uid]=(kind,a)
    by_id={a.pk:a for _,a in attempts.values()}
    for kind,bound,bucket in [('protected_answer_r151',40,commits),('integrity_advisory_r153',rules.ADVISORY_LIMIT,events)]:
        for row in d.events(kind,cid).order_by('pk').iterator(chunk_size=500):
            q=row.payload;a=by_id.get(q['attempt'])
            if not a or q['entrant']!=a.payload['entrant'] or q['actor']!=q['entrant'] or not a.pk<row.pk or not a.created_at<=row.created_at<parse_datetime(a.payload['deadline']) or len(bucket[a.pk])>=bound:raise ValueError('Invalid integrity evidence binding')
            if kind=='protected_answer_r151' and q['digest']!=rules.receipt_digest(a.pk,q['question'],q['index'],q['answer']):raise ValueError('Answer receipt changed')
            bucket[a.pk].append(row)
    tp=timed.plan(cid)
    for uid,(kind,a) in attempts.items():
        if not a.payload.get('integrity_policy'):continue
        current_binding(cid,a)
        out[uid].extend(rules.advisory_signals([r.payload for r in events[a.pk]]))
        if kind=='timed_attempt':
            questions=timed.attempt_questions(tp,a.payload);rows=commits[a.pk]
            _,answers,index,total=rules.next_question(questions,a.payload,[r.payload for r in rows])
            if index:
                elapsed=(rows[-1].created_at-a.created_at).total_seconds();correct=sum(q['correct']==answers.get(q['id']) for q in questions)
                out[uid].extend(rules.pace_signals(elapsed,index,correct,total));signatures[uid]=rules.distinctive_wrong_signature(questions,answers)
    for uid in rules.bounded_rare_matches(signatures):out[uid].append({'code':'shared_distinctive_wrong_answers','reason':'At least five shared wrong choices in a small matching group; review common misconceptions before drawing conclusions.'})
    cp=coding.plan(cid)
    if cp:
        rows=list(d.events('coding_submission',cid).order_by('pk')[:101]);sig={}
        if len(rows)>100:raise ValueError('Coding sample exceeds bound')
        for row in rows:
            uid=row.payload['entrant']
            if uid in sig or uid not in uidset:raise ValueError('Conflicting coding evidence')
            data=coding.checked_submission(cid,row,cp);sig[uid]=rules.distinctive_code_signature(data['source'])
        for uid in rules.rare_matches(sig):out[uid].append({'code':'distinctive_code_match','reason':'A substantial normalized lexical code sequence matches a small group; shared teaching examples may be legitimate.'})
    # Reused evidence and repeated recovery requests are review leads, not sanctions.
    seen=defaultdict(set)
    for digest,uid in d.events('submission',cid).values_list('payload__digest','payload__entrant').iterator(chunk_size=500):
        if uid not in uidset:raise ValueError('Unenrolled evidence')
        seen[digest].add(uid)
    for group in seen.values():
        if len(group)>1:
            for uid in group:
                if not any(x['code']=='repeated_evidence' for x in out[uid]):out[uid].append({'code':'repeated_evidence','reason':'Evidence digest repeated across distinct accounts; verify independent work.'})
    counts=Counter(d.events('integrity_recovery_request_r154',cid).values_list('payload__entrant',flat=True))
    for uid,count in counts.items():
        if count>=3:out[uid].append({'code':'repeated_session_recovery','reason':'Repeated supervised session recovery requests; network or device failure may explain this.'})
    return {uid:signals for uid,signals in out.items() if signals}


def finalist_signals(cid,uid):return risk_map(cid).get(uid,[])


def flagged_entrants(cid):return set(risk_map(cid))


def current_binding(cid,a):
    """Replay approved binding transfers without modifying attempt or deadline."""
    d=_d();binding=a.payload['client_binding'];last=a.pk
    rows=list(d.events('integrity_recovery_approved_r154',cid).filter(payload__attempt=a.pk).order_by('pk')[:9])
    if len(rows)>8:raise ValueError('Recovery history exceeds bound')
    for row in rows:
        q=row.payload;request=d.events('integrity_recovery_request_r154',cid).get(pk=q['request'])
        if not last<request.pk<row.pk or not a.created_at<=request.created_at<=row.created_at or q['entrant']!=a.payload['entrant'] or request.payload['entrant']!=q['entrant'] or request.payload['actor']!=q['entrant'] or request.payload['attempt']!=a.pk or request.payload['old_binding']!=binding or q['new_binding']!=request.payload['new_binding'] or len(q['new_binding'])!=64 or q['new_binding']==binding or row.created_at>=parse_datetime(a.payload['deadline']):raise ValueError('Invalid supervised recovery history')
        source_evidence(q['review_digest']);binding=q['new_binding'];last=row.pk
    return binding


@transaction.atomic
def request_recovery(user,cid,binding):
    d=_d();svc.lock()
    from .competition_enrollment_r144 import current_user
    user=current_user(user);uid=str(user.pk)
    e=d.events('entrant',cid).get(payload__entrant=uid);entry_policy(cid,e)
    if not is_protected(cid) or not isinstance(binding,str) or len(binding)!=64 or d.events('final_result',cid).exists():raise PermissionError('Protected session recovery unavailable')
    now=timezone.now();attempts=[a for a in DomainEvent.objects.filter(kind__in=[svc.PREFIX+'timed_attempt',svc.PREFIX+'coding_attempt'],payload__campaign=cid,payload__entrant=uid)[:3] if parse_datetime(a.payload['deadline'])>now]
    if len(attempts)!=1:raise ValueError('Active attempt required')
    a=attempts[0];old=current_binding(cid,a)
    if binding==old:raise ValueError('Original session is already authorized')
    requests=d.events('integrity_recovery_request_r154',cid).filter(payload__attempt=a.pk)
    prior=requests.filter(payload__old_binding=old,payload__new_binding=binding).first()
    if prior:return prior
    if requests.count()>=8:raise ValueError('Recovery request limit reached')
    return svc.append('integrity_recovery_request_r154',uuid4().hex,{'campaign':cid,'entrant':uid,'attempt':a.pk,'old_binding':old,'new_binding':binding},user)


@transaction.atomic
def approve_recovery(actor,cid,identity,review_digest,reason):
    d=_d();owner(actor);svc.lock()
    r=svc.latest('integrity_recovery_request_r154',identity)
    if not r or r.payload['campaign']!=cid or not is_protected(cid) or d.events('final_result',cid).exists():raise ValueError('Recovery unavailable')
    a=DomainEvent.objects.get(pk=r.payload['attempt']);q=r.payload
    if a.payload['campaign']!=cid or a.payload['entrant']!=q['entrant'] or current_binding(cid,a)!=q['old_binding'] or timezone.now()>=parse_datetime(a.payload['deadline']):raise ValueError('Recovery request stale or attempt expired')
    if d.events('timed_result',cid).filter(payload__attempt=a.pk).exists() or d.events('coding_submission',cid).filter(payload__attempt=a.pk).exists():raise ValueError('Attempt already submitted')
    source_evidence(review_digest)
    return svc.append('integrity_recovery_approved_r154',identity,{'campaign':cid,'entrant':q['entrant'],'attempt':a.pk,'request':r.pk,'new_binding':q['new_binding'],'reason':text(reason,400),'review_digest':review_digest},actor)


def clipboard_allowed(cid,uid):
    d=_d();rows=list(d.events('integrity_accommodation_r154',cid).filter(payload__entrant=uid)[:2])
    if len(rows)>1:raise ValueError('Conflicting accommodation')
    if not rows:return False
    row=rows[0];p=policy(cid)
    if not p or rows[0].payload['policy']!=p.pk:raise ValueError('Accommodation policy changed')
    source_evidence(row.payload['review_digest']);return True


@transaction.atomic
def accommodate(actor,cid,uid,reason,review_digest):
    d=_d();owner(actor);svc.lock();p=policy(cid);c=d.campaign(cid)
    if not p or timezone.now()>=parse_datetime(c.payload['starts_at']) or not d.events('entrant',cid).filter(payload__entrant=uid).exists() or clipboard_allowed(cid,uid):raise ValueError('Freeze accommodation before round begins')
    source_evidence(review_digest)
    return svc.append('integrity_accommodation_r154',uuid4().hex,{'campaign':cid,'entrant':uid,'policy':p.pk,'reason':text(reason,400),'review_digest':review_digest},actor)
