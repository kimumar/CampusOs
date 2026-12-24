"""Same-origin student collaboration consumer of the existing authorized handlers."""
from types import SimpleNamespace
from django.http import HttpResponseBadRequest,HttpResponseForbidden,JsonResponse
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET,require_http_methods
from .student_web_r133 import student_route,_marker_valid,_render
from cwic import views,collaboration,community052,objectives055,completion055


def ident(raw):
    if not isinstance(raw,str) or not raw.isascii() or not raw.isdecimal() or len(raw)>16:raise ValueError()
    n=int(raw)
    if not 0<n<2**53:raise ValueError()
    return n


def adapter(request,method='GET',data=None,cursor=None):
    return SimpleNamespace(user=request.user,method=method,data=data or {},query_params={'cursor':cursor} if cursor else {})


@student_route
@require_GET
def material(request,pk,pid):
    result=collaboration.material_preview_data(request,pk,pid)
    return JsonResponse(result.data if result.status_code==200 else {'detail':'Material unavailable.'},status=result.status_code)


@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def workspace(request,pk=None):
    if not views.access(request,'circles'):return HttpResponseForbidden('Study Circles unavailable.')
    issued=None
    if request.method=='POST':
        try:
            if not _marker_valid(request):return HttpResponseForbidden('Account changed.')
            if int(request.META.get('CONTENT_LENGTH') or '0')>16000:raise ValueError()
            p=request.POST;a=p.get('action');common={'csrfmiddlewaretoken','account_marker','action'}
            fields={'create':{'title'},'join':set(),'leave':set(),'join_invite':{'token'},'invite':{'account_id'},'post':{'body'},'report':{'id','reason'},'block':{'id'},'session':{'title','starts_at','minutes'},'complete':{'id'},'objective':{'title'},'personal':{'id','completed'},'group':{'id','completed'}}
            if a not in fields or set(p)!=common|fields[a] or any(len(p.getlist(k))!=1 for k in p):raise ValueError()
            if (pk is None)!=(a in ('create','join_invite')):raise ValueError()
            data={k:p[k] for k in fields[a]}
            for k in ('id','minutes'):
                if k in data:data[k]=ident(data[k])
            if 'completed' in data:
                if data['completed'] not in ('yes','no'):raise ValueError()
                data['completed']=data['completed']=='yes'
            req=adapter(request,'DELETE' if a=='leave' else 'POST',data)
            if a=='create':res=views.circles_data(req)
            elif a=='join_invite':res=community052.join_invite_data(req)
            elif a in ('join','leave'):res=views.circle_membership_data(req,pk)
            elif a=='invite':res=community052.invite_data(req,pk)
            elif a=='post':res=collaboration.posts_data(req,pk)
            elif a=='report':res=collaboration.report_post_data(req,pk,data['id'])
            elif a=='block':res=collaboration.block_data(req,pk,data['id'])
            elif a=='session':res=collaboration.sessions_data(req,pk)
            elif a=='complete':res=collaboration.completion_data(req,pk,data['id'])
            elif a=='personal':res=completion055.personal_progress_data(req,pk)
            else:res=objectives055.objectives_data(req,pk)
            if not 200<=res.status_code<300:return _render(request,screen='circles_r241',error='Action unavailable, already recorded, or not authorized.')
            if a=='invite':issued=res.data['invite_token']
            else:return redirect('cw_student_circle_r241',pk=pk) if pk and a!='leave' else redirect('cw_student_circles_r241')
        except (ValueError,TypeError,OverflowError,KeyError):return HttpResponseBadRequest('Invalid collaboration request.')
    try:
        if set(request.GET)-{'cursor'} or any(len(request.GET.getlist(k))!=1 for k in request.GET):raise ValueError()
        cursor=ident(request.GET['cursor']) if 'cursor' in request.GET else None
    except ValueError:return HttpResponseBadRequest('Invalid page.')
    req=adapter(request,cursor=cursor if pk is None else None);listing=views.circles_data(req)
    if listing.status_code!=200:return HttpResponseForbidden('Study Circles unavailable.')
    context={'circle_list':listing.data['results'],'next_cursor':listing.data['next_cursor'],'circle_pk':pk,'issued':issued}
    if pk:
        c=collaboration.get_circle(req,pk)
        if c:
            posts=collaboration.posts_data(adapter(request,cursor=cursor),pk);sessions=collaboration.sessions_data(req,pk);objectives=objectives055.objectives_data(req,pk)
            if any(r.status_code!=200 for r in (posts,sessions,objectives)) or not collaboration.get_circle(req,pk):return HttpResponseForbidden('Circle unavailable.')
            context.update(circle_title=c.title,posts=posts.data['results'],next_posts=posts.data['next_cursor'],sessions=sessions.data['results'],session_quota=sessions.data['session_quota'],objectives=objectives.data['results'],can_edit=objectives.data['can_edit'])
        else:
            membership=views.member(request.user)
            if not membership or not views.circle_query(membership).filter(pk=pk).exists():return HttpResponseForbidden('Circle unavailable.')
    return _render(request,screen='circles_r241',**context)
