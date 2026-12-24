from .career_visibility056 import visible, funding_data
from datetime import timedelta
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import AcademicMembership,Announcement,RepresentativeGrant,Circle,CircleMembership,DepartmentCompatibility,Opportunity,WorkLifeTool
from .policy import safe_worklife_url
from accounts.remote_content_m11_r35 import notices as current_notices
from .services import record_event
from .academic_scope052 import audience,grants,grant_scope,user_audience


def access(request,feature):
    from accounts.remote_enforcement_m11_r36 import fresh_content_state
    return fresh_content_state(request.user,feature,rights=feature=='account') is not None

def member(user):
    return AcademicMembership.objects.select_related('unit').filter(user=user,verified=True).first()

def page(q, request, *, newest=True):
    raw=request.query_params.get('cursor')
    if raw is not None:
        try: cursor=int(raw)
        except (ValueError,TypeError): raise ValueError('Invalid cursor')
        if not 0<cursor<2**63: raise ValueError('Invalid cursor')
        q=q.filter(id__lt=cursor) if newest else q.filter(id__gt=cursor)
    rows=list(q.order_by('-id' if newest else 'id')[:51])
    return rows[:50],rows[49].pk if len(rows)>50 else None

def circle_query(m, *, include_private=False):
    own=m.unit.department_id
    pairs=DepartmentCompatibility.objects.filter(approved=True).filter(Q(first_id=own)|Q(second_id=own)).values_list('first_id','second_id')
    ids={own}
    for a,b in pairs: ids.add(b if a==own else a)
    q=Circle.objects.filter(active=True,department_id__in=ids).filter(Q(university__isnull=True)|Q(university_id=m.unit.university_id))
    return q if include_private else q.filter(Q(private=False)|Q(pk__in=CircleMembership.objects.filter(user_id=m.user_id).values('circle_id')))

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def notices(request):
    if not access(request,'account'): return Response(status=403)
    from accounts.remote_content_m11_r35 import notices as current_notices
    response=Response(current_notices());response['Cache-Control']='private, no-store';return response

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def announcements(request):
    return announcements_data(request)


def announcements_data(request):
    from accounts.remote_m11_r12 import current as remote_controls
    if request.method=='POST' and not remote_controls()[1]['community_writes_enabled']:return Response({'detail':'New community content is temporarily paused.'},status=503)
    m=member(request.user)
    if not access(request,'connect'): return Response({'detail':'Campus Connect access is unavailable'},status=403)
    now=timezone.now()
    if request.method=='POST':
        if not m:return Response({'detail':'Verified academic membership required for publishing'},status=403)
        if not hasattr(request.data,'get'): return Response(status=400)
        title=request.data.get('title'); body=request.data.get('body'); grant_id=request.data.get('grant_id')
        if not isinstance(title,str) or not 1<=len(title.strip())<=160 or not isinstance(body,str) or not 1<=len(body.strip())<=4000: return Response(status=400)
        with transaction.atomic():
            from .models import AcademicUnit
            AcademicUnit.objects.select_for_update().get(pk=m.unit_id)
            current=AcademicMembership.objects.select_for_update().filter(pk=m.pk,verified=True,unit_id=m.unit_id,level=m.level).first()
            if not current or not current.level or not current.level.strip() or not access(request,'connect'):return Response(status=403)
            if grant_id is not None:
                if type(grant_id) is not int or not 0<grant_id<2**63:return Response(status=400)
                g=grants(request.user,current,lock=True,permission="announcements").filter(pk=grant_id).first()
                if not g:return Response(status=403)
                try:scope=grant_scope(g)
                except ValueError:return Response(status=403)
            else:
                g=grants(request.user,current,lock=True,permission="announcements").first()
                if not g:return Response(status=403)
                scope=grant_scope(g)
            recent=Announcement.objects.filter(publisher=request.user,created_at__gt=now-timedelta(minutes=1))
            if recent.count()>=5:return Response(status=429)
            if Announcement.objects.filter(title__iexact=title.strip(),body__iexact=body.strip(),expires_at__gt=now,withdrawn=False,**scope).exists():return Response(status=409)
            a=Announcement.objects.create(**scope,publisher=request.user,title=title.strip(),body=body.strip(),expires_at=now+timedelta(days=30))
            record_event(key=f'connect.announcement:{a.pk}',kind='connect.announcement.published',payload={'announcement_id':a.pk})
            if not access(request,'connect'):
                transaction.set_rollback(True);return Response(status=403)
        return Response({'id':a.pk},status=201)
    q=user_audience(request.user)
    try: rows,cursor=page(q,request)
    except ValueError: return Response(status=400)
    payload={'results':[{'id':a.pk,'title':a.title,'body':a.body,'created_at':a.created_at,'expires_at':a.expires_at} for a in rows],'next_cursor':cursor,'notice':current_notices()['notices']['connect']}
    if not access(request,'connect'):return Response(status=403)
    if rows and user_audience(request.user).filter(pk__in=[a.pk for a in rows]).count()!=len(rows):return Response(status=409)
    return opportunity_private(payload)

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def circles(request):
    return circles_data(request)


def circles_data(request):
    from accounts.remote_m11_r12 import current as remote_controls
    if request.method=='POST' and not remote_controls()[1]['community_writes_enabled']:return Response({'detail':'New community content is temporarily paused.'},status=503)
    m=member(request.user)
    if not access(request,'circles'): return Response({'detail':'Study Circles is currently unavailable for this account.'},status=403)
    if not m: return Response({'detail':'Verified academic membership required'},status=403)
    if request.method=='POST':
        if not hasattr(request.data,'get'): return Response(status=400)
        title=request.data.get('title'); cross=request.data.get('cross_university',False); private=request.data.get('private',False)
        if not isinstance(title,str) or not 1<=len(title.strip())<=120 or type(cross) is not bool or type(private) is not bool: return Response(status=400)
        with transaction.atomic():
            if not AcademicMembership.objects.select_for_update().filter(pk=m.pk,verified=True,unit_id=m.unit_id,level=m.level).exists(): return Response(status=403)
            if not access(request,'circles'):return Response(status=403)
            c=Circle.objects.create(title=title.strip(),department_id=m.unit.department_id,university_id=None if cross else m.unit.university_id,creator=request.user,private=private)
            CircleMembership.objects.create(circle=c,user=request.user)
            if not access(request,'circles'):
                transaction.set_rollback(True);return Response(status=403)
        return Response({'id':c.pk},status=201)
    try: rows,cursor=page(circle_query(m),request)
    except ValueError: return Response(status=400)
    payload={'results':[{'id':c.pk,'title':c.title,'department_id':c.department_id,'university_id':c.university_id,'private':c.private} for c in rows],'next_cursor':cursor,'notice':current_notices()['notices']['circles']}
    if not access(request,'circles'):return Response(status=403)
    latest=member(request.user)
    if not latest or (latest.pk,latest.unit_id,latest.level)!=(m.pk,m.unit_id,m.level):return Response(status=409)
    if rows and circle_query(latest).filter(pk__in=[c.pk for c in rows]).count()!=len(rows):return Response(status=409)
    return opportunity_private(payload)

@api_view(['POST','DELETE'])
@permission_classes([IsAuthenticated])
def circle_membership(request,pk):
    return circle_membership_data(request,pk)


def circle_membership_data(request,pk):
    if request.method=='DELETE':
        if not access(request,'account'):return Response(status=403)
        with transaction.atomic():
            request.user.__class__.objects.select_for_update().get(pk=request.user.pk)
            CircleMembership.objects.filter(circle_id=pk,user=request.user).delete()
        return Response(status=204)
    from accounts.remote_m11_r12 import current as remote_controls
    if not remote_controls()[1]['community_writes_enabled']:return Response(status=503)
    m=member(request.user)
    if not access(request,'circles') or not m: return Response(status=403)
    with transaction.atomic():
        request.user.__class__.objects.select_for_update().get(pk=request.user.pk)
        if not AcademicMembership.objects.select_for_update().filter(pk=m.pk,verified=True,unit_id=m.unit_id,level=m.level).exists(): return Response(status=403)
        c=circle_query(m).filter(pk=pk).first()
        if not c: return Response(status=404)
        if not access(request,'circles'):return Response(status=403)
        _,created=CircleMembership.objects.get_or_create(circle=c,user=request.user)
        if not access(request,'circles'):
            transaction.set_rollback(True);return Response(status=403)
    return Response({'joined':True},status=201 if created else 200)

def opportunity_private(data=None,status=200):
    response=Response(data,status=status);response['Cache-Control']='private, no-store';return response


def opportunity_access(request):
    from accounts.academic_workspace_r141 import fresh_user
    try:fresh_user(request.user,'opportunities')
    except PermissionError:return False
    return True


def opportunity_payload(o,now):
    evidence=getattr(o,'assessment',None)
    return {'id':o.pk,'title':o.title,'source_url':o.source_url,'deadline':o.deadline,'category':o.category,'last_verified':o.verified_at,
            'source':evidence.source.name if evidence else 'Official listing — review source URL',
            'nigeria_eligibility_status':'confirmed' if evidence and evidence.status=='confirmed' and evidence.eligibility_excerpt else 'unknown'}|funding_data(o,now)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def opportunities(request):
    return opportunity_catalogue(request)


def opportunity_catalogue(request):
    if not opportunity_access(request):return opportunity_private(status=403)
    now=timezone.now();q=visible(now,user=request.user).select_related('assessment__source')
    try:
        from .career_pipeline_m04 import catalogue_filters
        query,category=catalogue_filters(request.query_params.get('q',''),request.query_params.get('category',''))
        if query:q=q.filter(title__icontains=query)
        if category:q=q.filter(category=category)
        rows,cursor=page(q,request)
    except ValueError:return opportunity_private(status=400)
    payload={'results':[opportunity_payload(o,now) for o in rows],'next_cursor':cursor,'notice':current_notices()['notices']['opportunities']}
    if not opportunity_access(request):return opportunity_private(status=403)
    return opportunity_private(payload)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def opportunity_detail_r86(request,pk):
    return opportunity_detail_data(request,pk)


def opportunity_detail_data(request,pk):
    if not opportunity_access(request):return opportunity_private(status=403)
    now=timezone.now()
    o=visible(now,user=request.user).select_related('assessment__source').filter(pk=pk).first()
    if not o:return opportunity_private(status=404)
    payload=opportunity_payload(o,now)
    if not opportunity_access(request):return opportunity_private(status=403)
    return opportunity_private(payload)

from django.views.decorators.gzip import gzip_page

@gzip_page
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def worklife(request):
    if not access(request,'worklife'): return Response(status=403)
    try: rows,cursor=page(WorkLifeTool.objects.filter(active=True).only('pk','tool_id','name','url','category'),request)
    except ValueError: return Response(status=400)
    response=Response({'results':[{'id':t.tool_id,'name':t.name,'url':t.url,'category':t.category} for t in rows if safe_worklife_url(t.url)],'next_cursor':cursor,'notice':current_notices()['notices']['worklife']})
    if not access(request,'worklife'):return Response(status=403)
    response['Cache-Control']='private, no-store'
    return response

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def publishing_grants(request):
    m=member(request.user)
    if not access(request,'connect'):return Response({'detail':'Campus Connect access is unavailable'},status=403)
    if not m:return Response({'results':[],'legacy_class_grant':False})
    result=[]
    from .rep_authority_r178 import authorized_ids
    permissions={p:set(authorized_ids(m.unit_id,m.level,p)) for p in ('announcements','invitations')}
    for g in grants(request.user,m).select_related('unit','course')[:100]:
        try:grant_scope(g)
        except ValueError:continue
        result.append({'id':g.pk,'kind':g.kind,'faculty':g.faculty,'unit_id':g.unit_id,'level':g.level,'course_id':g.course_id,'expires_at':g.expires_at,'permissions':[p for p,ids in permissions.items() if g.pk in ids]})
    if not access(request,'connect'):return Response(status=403)
    return opportunity_private({'results':result,'legacy_class_grant':False})
