"""Private support lifecycle using existing tickets. No automatic resolution or payments."""
from django.db import transaction
from django.utils import timezone
from .models import StudentUser,SupportTicket,SupportMessageR180
from .support_rules_r180 import TOPICS,MAX_THREAD_MESSAGES,message,help_text,triage,CONTEXT_TOPICS,UNKNOWN,thread_fingerprint,case_status
from cwic.ai_quota_rules_m25b import require_request_id


def student(actor,lock=False):
    if not getattr(actor,'is_authenticated',False):raise PermissionError('Verified account required')
    q=StudentUser.objects.select_for_update() if lock else StudentUser.objects
    u=q.filter(pk=actor.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if u is None:raise PermissionError('Verified account required')
    return u


def owned(actor,pk,lock=False):
    if type(pk) is not int or not 0<pk<2**63:raise ValueError('Invalid ticket')
    q=SupportTicket.objects.select_for_update() if lock else SupportTicket.objects
    row=q.filter(pk=pk,user=student(actor)).first()
    if row is None:raise PermissionError('Ticket unavailable')
    return row


def optional_allowed(t):
    return not t.is_resolved and t.chat_topic=='feature_help' and not triage(t.chat_topic,t.message)['sensitive']


def review_snapshot(t):
    rows=list(t.chat_messages.order_by('pk').values_list('pk','source','body','request_id','created_at')[:MAX_THREAD_MESSAGES+1])
    # No transcript or body is stored in the review token, only the digest.
    ticket={'id':t.pk,'account':str(t.user_id),'category':t.category,'topic':t.chat_topic,'message':t.message,'resolved':t.is_resolved,'escalated_at':t.escalated_at.isoformat() if t.escalated_at else None}
    return thread_fingerprint(ticket,[list(r[:-1])+[r[-1].isoformat()] for r in rows])


def projection(t):
    return {'id':t.pk,'category':t.category,'optional_feature_help':optional_allowed(t), 'status':case_status(t.is_resolved,t.escalated_at), 'topic':t.chat_topic,'created_at':t.created_at.isoformat(),'escalated_at':t.escalated_at.isoformat() if t.escalated_at else None,'resolved':t.is_resolved,'human_assistance_available':True}


@transaction.atomic
def start(actor,topic,body,request_id):
    request_id=require_request_id(request_id);body=message(body)
    if type(topic) is not str or topic not in TOPICS:raise ValueError('Unknown support topic')
    u=student(actor,True)
    prior=SupportTicket.objects.filter(user=u,chat_request_id=request_id).first()
    if prior:
        if prior.chat_topic!=topic or prior.message!=body:raise ValueError('Request already used')
        return projection(prior)
    from .supervision_r179 import current
    from django.db import DatabaseError
    from .supervision_rules_r179 import DEFAULT
    try:
        with transaction.atomic():_,policy=current()
    except (DatabaseError,ValueError,PermissionError,RuntimeError):
        policy={**DEFAULT,'automated_help':False}
    route=triage(topic,body)
    state=None
    if policy['automated_help']:
        from .support_investigation_r181 import investigate
        # Optional help must not block private human escalation when a dependency fails.
        try:
            with transaction.atomic():state=investigate(u,route['topic'])
        except (DatabaseError,ValueError,PermissionError,RuntimeError,KeyError,TypeError):state=None
    # Human escalation is always reachable even when help is disabled.
    now=timezone.now();category=route['category']
    answer=help_text(route['topic'],policy,state,feature=route['feature'],sensitive=route['sensitive'])
    needs_review=route['human'] or category in policy['priority_categories'] or not policy['automated_help'] or (route['topic'] in CONTEXT_TOPICS and (state is None or answer==UNKNOWN))
    t=SupportTicket.objects.create(user=u,category=category,message=body,chat_request_id=request_id,chat_topic=topic,escalated_at=now if needs_review else None)
    if answer:SupportMessageR180.objects.create(ticket=t,source='automated',body=answer,request_id='initial-help')
    return projection(t)


@transaction.atomic
def reply(actor,pk,body,request_id):
    key='student:'+require_request_id(request_id);body=message(body);student(actor,True)
    t=owned(actor,pk,True)
    prior=t.chat_messages.filter(request_id=key).first()
    if prior:
        if prior.body!=body:raise ValueError('Request already used')
        return projection(t)
    if t.is_resolved:raise ValueError('Ticket closed; create a new support request')
    if t.chat_messages.count()>=MAX_THREAD_MESSAGES-1:raise ValueError('Thread limit reached; request human assistance')
    SupportMessageR180.objects.create(ticket=t,source='student',body=body,request_id=key)
    # Follow-ups require human review; no automatic resolution or model calls.
    if t.escalated_at is None:t.escalated_at=timezone.now();t.save(update_fields=['escalated_at'])
    return projection(t)


@transaction.atomic
def escalate(actor,pk):
    student(actor,True);t=owned(actor,pk,True)
    if t.is_resolved:raise ValueError('Ticket closed; create a new support request')
    if t.escalated_at is None:t.escalated_at=timezone.now();t.save(update_fields=['escalated_at'])
    return projection(t)


def thread(actor,pk):
    t=owned(actor,pk)
    rows=list(t.chat_messages.order_by('pk')[:MAX_THREAD_MESSAGES])
    student(actor)
    return {**projection(t),'optional_feature_help':optional_allowed(t) and not any(triage('feature_help',r.body)['sensitive'] for r in rows if r.source=='student' and not r.request_id.startswith('lifecycle:')),'messages':[{'source':'student','body':t.message,'created_at':t.created_at.isoformat()}]+[{'source':r.source,'body':r.body,'created_at':r.created_at.isoformat()} for r in rows]}


def cases(actor,before=None):
    u=student(actor);q=SupportTicket.objects.filter(user=u)
    if before is not None:
        if type(before) is not int or not 0<before<2**63:raise ValueError('Invalid page cursor')
        q=q.filter(pk__lt=before)
    rows=list(q.order_by('-pk')[:21]);student(actor);return {'cases':[projection(t) for t in rows[:20]],'next':rows[19].pk if len(rows)>20 else None}


@transaction.atomic
def publish_reviewed(actor,ticket_id,draft_id,expected):
    from .business_m09 import owner
    from .owner_review_r178 import ticket_context
    owner(actor)
    owner(StudentUser.objects.select_for_update().get(pk=actor.pk))
    t=SupportTicket.objects.select_for_update().get(pk=ticket_id)
    if t.is_resolved:raise ValueError('Ticket closed; review a new support request')
    key='owner-draft:'+str(draft_id)
    if t.chat_messages.filter(request_id=key).exists():raise ValueError('Reply already published')
    if type(expected) is not str or review_snapshot(t)!=expected:raise ValueError('Support thread changed; review again')
    ctx=ticket_context(actor,ticket_id,draft_id)
    if t.chat_messages.count()>=MAX_THREAD_MESSAGES:raise ValueError('Support thread limit reached')
    body=message(ctx['draft'])
    SupportMessageR180.objects.create(ticket=t,source='owner',body=body,request_id=key)
    from cwic.services import record_event
    record_event(key='support-reviewed-r245:'+str(draft_id),kind='business.support_reply_reviewed_r245',payload={'actor':str(actor.pk),'ticket':t.pk,'draft':draft_id,'review_sha256':expected})
    return projection(t)


@transaction.atomic
def lifecycle(actor,pk,action,request_id):
    """Explicit student-confirmed resolution/reopen; immutable replay receipt."""
    if action not in ('resolve','reopen'):raise ValueError('Invalid lifecycle action')
    key='lifecycle:'+require_request_id(request_id)
    student(actor,True);t=owned(actor,pk,True)
    body='Student confirmed the support issue is resolved.' if action=='resolve' else 'Student reopened the support case and requested human review.'
    prior=t.chat_messages.filter(request_id=key).first()
    if prior:
        if prior.source!='student' or prior.body!=body:raise ValueError('Request already used')
        return projection(t)
    if t.is_resolved==(action=='resolve'):raise ValueError('Case already in requested state')
    if t.chat_messages.count()>=MAX_THREAD_MESSAGES:raise ValueError('Case history full; create a new case for human help')
    SupportMessageR180.objects.create(ticket=t,source='student',body=body,request_id=key)
    t.is_resolved=action=='resolve'
    if action=='reopen':t.escalated_at=timezone.now()
    t.save(update_fields=['is_resolved','escalated_at'])
    return projection(t)


def optional_help(actor,pk,feature,request_id,authorize):
    """Durable one-request fallback before optional admission; no retry spend."""
    from .support_optional_r187 import reference,FALLBACK,run
    from .assessment_guard_r147 import active
    from .supervision_r179 import current as support_policy
    from django.db import DatabaseError
    import http.client
    reference(feature)
    if not callable(authorize) or authorize() is not True:raise PermissionError('Support session changed')
    # Bind idempotency to the selected feature. Cross-feature reuse is rejected.
    request_id=require_request_id(request_id);key='optional:'+request_id+':'+feature
    with transaction.atomic():
        student(actor,True);t=owned(actor,pk,True)
        prior=t.chat_messages.filter(request_id__startswith='optional:'+request_id+':').first()
        if prior:
            if prior.request_id!=key:raise ValueError('Request already used')
            return projection(t)
        if not optional_allowed(t) or active(actor):raise PermissionError('Optional support only on an open feature-help case outside an assessment')
        if t.chat_messages.count()>=MAX_THREAD_MESSAGES-1:raise ValueError('Thread limit reached; request human assistance')
        if any(triage('feature_help',b)['sensitive'] for b in t.chat_messages.filter(source='student').exclude(request_id__startswith='lifecycle:').values_list('body',flat=True)[:MAX_THREAD_MESSAGES]):raise PermissionError('Human review required')
        marker=SupportMessageR180.objects.create(ticket=t,source='automated',body=FALLBACK,request_id=key)
    def current():
        if authorize() is not True:return False
        u=student(actor)
        return support_policy()[1]['automated_help'] is True and not active(u) and SupportTicket.objects.filter(pk=pk,user=u,is_resolved=False,chat_topic='feature_help').exists() and not SupportMessageR180.objects.filter(ticket_id=pk,pk__gt=marker.pk).exists()
    try:answer=run(actor,feature,current) if current() else None
    except (ValueError,PermissionError,OSError,RuntimeError,DatabaseError,http.client.HTTPException):answer=None
    if authorize() is not True:raise PermissionError('Support session changed')
    with transaction.atomic():
        student(actor,True);t=owned(actor,pk,True)
        try:
            with transaction.atomic():usable=answer is not None and current()
        except (ValueError,PermissionError,OSError,RuntimeError,DatabaseError,http.client.HTTPException):usable=False
        if usable:
            SupportMessageR180.objects.filter(pk=marker.pk,ticket=t,request_id=key,body=FALLBACK).update(body=answer)
        return projection(t)
