"""Same-origin authenticated class invitation workspace; token never in query string."""
from django.http import HttpResponseBadRequest,HttpResponseForbidden,HttpResponseRedirect
from django.urls import reverse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from .student_web_r133 import student_route,_marker_valid,_render
from .support_web_r182 import current_session,integer
from cwic import class_invite_r182 as service
from cwic import class_delegate_r351 as delegates
from cwic.models import AcademicMembership
from cwic.academic_scope052 import grants

@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def workspace(request):
    try:
        u=current_session(request);preview=None;issued=None;token=None
        if request.method=='POST':
            if not _marker_valid(request):raise PermissionError('Account changed')
            if int(request.META.get('CONTENT_LENGTH') or '0')>16000:raise ValueError('Request too large')
            a=request.POST.get('action');common={'csrfmiddlewaretoken','account_marker','action'}
            keys={'preview':{'token'},'join':{'token','confirmed','review'},'issue':{'grant_id'},'leave':set(),'revoke':{'id'},'publish':{'grant_id','title','body'},'appoint':{'email','permissions'},'appointment_respond':{'id','accept','permissions'},'appointment_revoke':{'id'},'appointment_permissions':{'id','permissions'}}
            if a not in keys or set(request.POST)!=common|keys[a] or any(len(request.POST.getlist(k))!=1 for k in request.POST):raise ValueError('Invalid action')
            if a=='preview':token=request.POST['token'];preview=service.preview(u,token)
            elif a=='join':service.join(u,request.POST['token'],request.POST['confirmed']=='yes',request.POST['review']);return HttpResponseRedirect(reverse('cw_student_class_r182'))
            elif a=='leave':service.leave(u);return HttpResponseRedirect(reverse('cw_student_class_r182'))
            elif a=='revoke':service.revoke(u,integer(request.POST['id']));return HttpResponseRedirect(reverse('cw_student_class_r182'))
            elif a=='publish':
                from cwic.views import announcements_data
                from types import SimpleNamespace
                result=announcements_data(SimpleNamespace(user=u,method='POST',data={'grant_id':integer(request.POST['grant_id']),'title':request.POST['title'],'body':request.POST['body']},query_params={}))
                if result.status_code!=201:return HttpResponseBadRequest('Announcement not published; check authority or duplicate.')
                return HttpResponseRedirect(reverse('cw_student_class_r182'))
            elif a in ('appoint','appointment_permissions'):
                allowed={'announcements':['announcements'],'invitations':['invitations'],'both':['announcements','invitations']}
                chosen=allowed.get(request.POST['permissions'])
                if chosen is None:raise ValueError('Select permissions')
                if a=='appoint':delegates.appoint(u,request.POST['email'],chosen)
                else:delegates.manage(u,integer(request.POST['id']),chosen)
                return HttpResponseRedirect(reverse('cw_student_class_r182'))
            elif a=='appointment_respond':
                if request.POST['accept'] not in ('yes','no'):raise ValueError('Explicit decision required')
                chosen={'announcements':['announcements'],'invitations':['invitations'],'announcements,invitations':['announcements','invitations']}.get(request.POST['permissions'])
                if not chosen:raise ValueError('Invalid reviewed permissions')
                delegates.respond(u,integer(request.POST['id']),request.POST['accept']=='yes',chosen);return HttpResponseRedirect(reverse('cw_student_class_r182'))
            elif a=='appointment_revoke':
                delegates.manage(u,integer(request.POST['id']));return HttpResponseRedirect(reverse('cw_student_class_r182'))
            else:issued=service.issue(u,integer(request.POST['grant_id']))
        if request.GET:raise ValueError('Invalid class view')
        state=service.current(u);m=AcademicMembership.objects.filter(user=u,verified=True).select_related('unit').first()
        roles=list(grants(u,m).values('pk','level')[:3]) if m else []
        administration=delegates.state(u)
        if m:
            from cwic.rep_authority_r178 import authorized_ids
            for role in roles:
                role['can_publish']=role['pk'] in authorized_ids(m.unit_id,m.level,'announcements')
                role['can_invite']=role['pk'] in authorized_ids(m.unit_id,m.level,'invitations')
        current_session(request)
        return _render(request,screen='class_r182',class_state=state,class_preview=preview,class_token=token,class_issued=issued,class_roles=roles,class_admin=administration)
    except PermissionError:return HttpResponseForbidden('Class invitation unavailable.')
    except (ValueError,TypeError,OverflowError):return HttpResponseBadRequest('Invalid class request or limit reached. Return to Campus Life and retry.')
