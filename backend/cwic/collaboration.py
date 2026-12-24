from datetime import timedelta
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import (AcademicMembership,Announcement,CircleMembership,CirclePost,CircleSession,CircleCompletion,UserBlock,Report,PolicyDocument,PolicyAcceptance)
from .views import access,member,circle_query,page
from .services import record_event
from .academic_scope052 import user_audience

def tier_current(user,quota):
    from accounts.remote_enforcement_m11_r36 import fresh_content_state
    return fresh_content_state(user,'circles',paid=not quota['limited']) is not None

def valid_text(v,n):return isinstance(v,str) and 1<=len(v.strip())<=n

FREE_SESSION_LIMIT=2
FREE_SESSION_WINDOW=timedelta(days=7)


def quota_config(now=None):
    # Explicit opt-in through versioned Owner Control policy. No cached values.
    from accounts.academic_quota_m24 import current
    _,p=current()
    return p['collaboration'],FREE_SESSION_WINDOW.days


def session_quota(user, now=None, exclude_session_id=None):
    """Free accounts may schedule or complete one distinct collaborative session per rolling week."""
    now=now or timezone.now()
    limit,days=quota_config(now)
    window=timedelta(days=days)
    from .access056 import decisions
    if decisions(user,now)['paid_access']:
        return {'limited':False,'limit':None,'used':0,'remaining':None,'window_days':days,'resets_at':None}
    created=CircleSession.objects.filter(creator=user,starts_at__gte=now-window)
    if exclude_session_id is not None:
        created=created.exclude(pk=exclude_session_id)
    uses={pk:when for pk,when in created.values_list('pk','starts_at')}
    for session_id,when in CircleCompletion.objects.filter(user=user,recorded_at__gte=now-window).values_list('session_id','recorded_at'):
        uses[session_id]=min(uses.get(session_id,when),when)
    used=len(uses)
    first=min(uses.values()) if uses else None
    resets_at=first+window if first else None
    return {'limited':True,'limit':limit,'used':min(used,limit),'remaining':max(0,limit-used),'window_days':days,'resets_at':resets_at}

def get_circle(request,pk,lock=False,rights=False):
    if lock:
        from accounts.remote_enforcement_m11_r36 import permits_feature_content
        current=request.user.__class__.objects.select_for_update().filter(pk=request.user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
        if current is None or not permits_feature_content(current,'circles',timezone.now()):return None
    elif rights:
        # Reporting/blocking remains available without community entitlement.
        if not access(request,'account'):return None
    else:
        from accounts.academic_workspace_r141 import fresh_user
        try:fresh_user(request.user,'circles')
        except PermissionError:return None
    m=member(request.user)
    if not m:return None
    if lock and not AcademicMembership.objects.select_for_update().filter(pk=m.pk,verified=True,unit_id=m.unit_id,level=m.level).exists():return None
    q=circle_query(m).filter(pk=pk,circlemembership__user=request.user)
    return (q.select_for_update() if lock else q).first()

def visible_posts(request,c):
    blocked=UserBlock.objects.filter(user=request.user).values('blocked_id')
    blocking=UserBlock.objects.filter(blocked=request.user).values('user_id')
    return CirclePost.objects.filter(circle=c,withdrawn=False).exclude(author_id__in=blocked).exclude(author_id__in=blocking)

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def posts(request,pk):
    return posts_data(request,pk)


def posts_data(request,pk):
    from accounts.remote_m11_r12 import current
    if request.method=='POST' and not current()[1]['community_writes_enabled']:return Response({'detail':'New community content is temporarily paused.'},status=503)
    if request.method=='POST':
        body=request.data.get('body') if hasattr(request.data,'get') else None
        if not valid_text(body,2000):return Response(status=400)
        with transaction.atomic():
            c=get_circle(request,pk,lock=True)
            if not c:return Response(status=404)
            now=timezone.now()
            if CirclePost.objects.filter(author=request.user,created_at__gt=now-timedelta(minutes=1)).count()>=5:return Response(status=429)
            if CirclePost.objects.filter(circle=c,author=request.user,body=body.strip(),created_at__gt=now-timedelta(minutes=5),withdrawn=False).exists():return Response({'detail':'Duplicate post'},status=409)
            p=CirclePost.objects.create(circle=c,author=request.user,body=body.strip())
            if not get_circle(request,pk,lock=True):
                transaction.set_rollback(True);return Response(status=403)
        return Response({'id':p.pk},status=201)
    c=get_circle(request,pk)
    if not c:return Response(status=404)
    try:rows,cursor=page(visible_posts(request,c),request)
    except ValueError:return Response(status=400)
    # No email, profile, university or private study data exposed.
    payload={'results':[{'id':p.pk,'author_id':str(p.author_id),'body':p.body,'created_at':p.created_at} for p in rows],'next_cursor':cursor}
    if not get_circle(request,pk) or visible_posts(request,c).filter(pk__in=[p.pk for p in rows]).count()!=len(rows):return Response(status=404)
    response=Response(payload);response['Cache-Control']='private, no-store';return response

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def material_preview(request,pk,pid):
    return material_preview_data(request,pk,pid)


def material_preview_data(request,pk,pid):
    """A plain-text peer contribution; never a verified grade, file or instruction."""
    from .notice_rules055c import material_projection
    if not access(request,'circles') or not access(request,'smart_notes') or not access(request,'study'):return Response(status=403)
    c=get_circle(request,pk)
    if not c:return Response(status=404)
    p=visible_posts(request,c).filter(pk=pid).first()
    if p is None:return Response(status=404)
    try:payload=material_projection(c.pk,p.pk,p.body)
    except ValueError:return Response(status=400)
    if not get_circle(request,pk) or not access(request,'smart_notes') or not access(request,'study') or not visible_posts(request,c).filter(pk=pid,body=p.body).exists():return Response(status=404)
    response=Response(payload);response['Cache-Control']='private, no-store';return response


@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def sessions(request,pk):
    return sessions_data(request,pk)


def sessions_data(request,pk):
    from accounts.remote_m11_r12 import current
    if request.method=='POST' and not current()[1]['community_writes_enabled']:return Response({'detail':'New community content is temporarily paused.'},status=503)
    if request.method=='POST':
        if not hasattr(request.data,'get'):return Response(status=400)
        title=request.data.get('title'); raw=request.data.get('starts_at'); minutes=request.data.get('minutes')
        try:start=parse_datetime(raw) if isinstance(raw,str) else None
        except ValueError:start=None
        now=timezone.now()
        if not valid_text(title,120) or start is None or timezone.is_naive(start) or not now<=start<=now+timedelta(days=30) or type(minutes) is not int or not 5<=minutes<=180:return Response(status=400)
        with transaction.atomic():
            locked_user=request.user.__class__.objects.select_for_update().get(pk=request.user.pk)
            c=get_circle(request,pk,lock=True)
            if not c or c.creator_id!=locked_user.pk:return Response(status=404)
            # Re-read the clock after acquiring the account/circle lock. An
            # entitlement or start time can expire while awaiting admission.
            now=timezone.now()
            if not now<=start<=now+timedelta(days=30):return Response({'detail':'Session time changed; review and retry.'},status=400)
            quota=session_quota(locked_user,now)
            from accounts.academic_quota_m24 import current as academic_quota_current
            if quota['limited'] and minutes>academic_quota_current()[1]['collaboration_minutes']:
                return Response({'detail':'This session exceeds your Free duration allowance.'},status=403)
            if quota['limited'] and quota['remaining']<=0:
                return Response({'detail':'Your configured Free collaborative study allowance is exhausted. Check the current limit and reset time.','session_quota':quota},status=429)
            end=start+timedelta(minutes=minutes)
            if CircleSession.objects.filter(circle=c,starts_at__lt=end,ends_at__gt=start).exists():return Response({'detail':'Conflicting session'},status=409)
            s=CircleSession.objects.create(circle=c,creator=locked_user,title=title.strip(),starts_at=start,ends_at=end)
            record_event(key=f'circle.scheduled:{s.pk}',kind='circle.session.scheduled',payload={'session_id':s.pk})
            if not tier_current(locked_user,quota):
                transaction.set_rollback(True);return Response(status=403)
        return Response({'id':s.pk},status=201)
    c=get_circle(request,pk)
    if not c:return Response(status=404)
    try:rows,cursor=page(CircleSession.objects.filter(circle=c,ends_at__gt=timezone.now()-timedelta(days=7)),request)
    except ValueError:return Response(status=400)
    now=timezone.now()
    from accounts.academic_workspace_r141 import fresh_user
    try:current_user=fresh_user(request.user,'circles')
    except PermissionError:return Response(status=403)
    payload={'server_time':now,'results':[{'id':s.pk,'title':s.title,'starts_at':s.starts_at,'ends_at':s.ends_at} for s in rows],'next_cursor':cursor,'session_quota':session_quota(current_user,now)}
    if not get_circle(request,pk):return Response(status=404)
    if not tier_current(current_user,payload['session_quota']):return Response(status=403)
    response=Response(payload);response['Cache-Control']='private, no-store';return response

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def completion(request,pk,sid):
    return completion_data(request,pk,sid)


def completion_data(request,pk,sid):
    with transaction.atomic():
        locked_user=request.user.__class__.objects.select_for_update().get(pk=request.user.pk)
        c=get_circle(request,pk,lock=True)
        if not c:return Response(status=404)
        s=CircleSession.objects.filter(circle=c,pk=sid).first();now=timezone.now()
        if not s or not s.ends_at<=now<=s.ends_at+timedelta(days=7):return Response(status=404)
        existing=CircleCompletion.objects.filter(session=s,user=locked_user).first()
        if existing:
            quota=session_quota(locked_user,now)
            if not tier_current(locked_user,quota):return Response(status=403)
            return Response({'completion_id':existing.pk,'self_reported':True,'session_quota':quota},status=200)
        quota=session_quota(locked_user,now,exclude_session_id=s.pk)
        from accounts.academic_quota_m24 import current as academic_quota_current
        if quota['limited'] and (s.ends_at-s.starts_at).total_seconds()>60*academic_quota_current()[1]['collaboration_minutes']:
            return Response({'detail':'This session exceeds the Free duration allowance.'},status=403)
        if quota['limited'] and quota['remaining']<=0:
            return Response({'detail':'Your configured Free collaborative study allowance is exhausted. Check the current limit and reset time.','session_quota':quota},status=429)
        done=CircleCompletion.objects.create(session=s,user=locked_user)
        record_event(key=f'circle.complete:{done.pk}',kind='circle.session.completed',payload={'completion_id':done.pk})
        if not tier_current(locked_user,quota):
            transaction.set_rollback(True);return Response(status=403)
        quota=session_quota(locked_user,now)
    # Self-reported attendance is not proof of mastery or continuous participation.
    return Response({'completion_id':done.pk,'self_reported':True,'session_quota':quota},status=201)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def report_post(request,pk,pid):
    return report_post_data(request,pk,pid)


def report_post_data(request,pk,pid):
    reason=request.data.get('reason') if hasattr(request.data,'get') else None
    if not valid_text(reason,400):return Response(status=400)
    c=get_circle(request,pk,rights=True)
    if not c:return Response(status=404)
    p=visible_posts(request,c).filter(pk=pid).first()
    if not p:return Response(status=404)
    _,created=Report.objects.get_or_create(reporter=request.user,post=p,defaults={'reason':reason.strip()})
    return Response({'reported':True},status=201 if created else 200)

@api_view(['POST','DELETE'])
@permission_classes([IsAuthenticated])
def block(request,pk,pid):
    return block_data(request,pk,pid)


def block_data(request,pk,pid):
    c=get_circle(request,pk,rights=True)
    if not c:return Response(status=404)
    p=CirclePost.objects.filter(circle=c,pk=pid).first()
    if not p or p.author_id==request.user.pk:return Response(status=404)
    if request.method=='DELETE':UserBlock.objects.filter(user=request.user,blocked_id=p.author_id).delete()
    else:UserBlock.objects.get_or_create(user=request.user,blocked_id=p.author_id)
    return Response({'blocked':request.method=='POST'})

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def report_notice(request,pid):
    return report_notice_data(request,pid)


def report_notice_data(request,pid):
    reason=request.data.get('reason') if hasattr(request.data,'get') else None
    if not access(request,'account'):return Response(status=403)
    if not valid_text(reason,400):return Response(status=400)
    p=user_audience(request.user).filter(pk=pid).first()
    if not p:return Response(status=404)
    _,created=Report.objects.get_or_create(reporter=request.user,announcement=p,defaults={'reason':reason.strip()})
    return Response({'reported':True},status=201 if created else 200)

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def policies(request):
    if not access(request,'account'):return Response(status=403)
    from accounts.legal_acceptance_m11_r35 import acknowledge,status
    if request.method=='POST':
        if not hasattr(request.data,'get'):return Response(status=400)
        try:result=acknowledge(request.user,request.data.get('id'),request.data.get('document_sha256'))
        except ValueError:return Response(status=400)
        except LookupError:return Response(status=404)
        except RuntimeError:return Response({'detail':'Policy changed; review the latest exact version.'},status=409)
        except PermissionError:return Response(status=403)
        response=Response(result);response['Cache-Control']='private, no-store';return response
    from accounts.legal_pricing_m09_r31 import disclosure,PRICING_KEYS
    from accounts.policy_runtime_m09 import pricing_disclosure
    rows=status(request.user)
    quote=pricing_disclosure() if any(r['key'] in PRICING_KEYS for r in rows) else None
    for r in rows:r['current_price_disclosure']=disclosure(r['key'],quote=quote)
    response=Response({'results':rows,'reacceptance_required':any(not r['accepted'] for r in rows)})
    response['Cache-Control']='private, no-store';return response

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def session_detail(request,pk,sid):
    circle=get_circle(request,pk)
    if not circle:return Response(status=404)
    now=timezone.now();s=CircleSession.objects.filter(circle=circle,pk=sid,ends_at__gt=now-timedelta(days=7)).first()
    if not s:return Response(status=404)
    from accounts.academic_workspace_r141 import fresh_user
    try:current_user=fresh_user(request.user,'circles')
    except PermissionError:return Response(status=403)
    now=timezone.now()
    quota=session_quota(current_user,now,exclude_session_id=s.pk)
    from accounts.academic_quota_m24 import current as academic_quota_current
    if quota['limited'] and not CircleCompletion.objects.filter(user=request.user,session=s).exists():
        if (s.ends_at-s.starts_at).total_seconds()>60*academic_quota_current()[1]['collaboration_minutes']:
            return Response({'detail':'This session exceeds the Free duration allowance.'},status=403)
        if quota['remaining']<=0:return Response({'detail':'Your Free session allowance is exhausted.','session_quota':quota},status=429)
    if not get_circle(request,pk):return Response(status=404)
    if not tier_current(current_user,quota):return Response(status=403)
    response=Response({'id':s.pk,'title':s.title,'starts_at':s.starts_at,'ends_at':s.ends_at,'server_time':now})
    response['Cache-Control']='private, no-store';return response
