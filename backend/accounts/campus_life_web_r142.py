"""Same-origin Campus Life; shared eligible placement and explicit interactions."""
from uuid import uuid4
from types import SimpleNamespace
from django.http import HttpResponseBadRequest,HttpResponseForbidden
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from .student_web_r133 import student_route,_render,_marker_valid
from .campus_life_r142 import permitted,catalogue
from . import campaign_delivery_r65 as delivery
from .group_d_r70 import placements_enabled
from .campaign_views_r64 import ERRORS

HOSTS={'home':'campus_life','deals':'student_deals','events':'events','advertisements':'advertisement_directory'}

@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def workspace(request,section='home'):
    if section not in ('home','notices','deals','events','advertisements','university','registry'):return HttpResponseBadRequest('Unknown Campus Life section.')
    user=request.user
    from .commercial_availability_m27c import enabled
    if section=='advertisements' and not enabled('advertisement_directory'):return HttpResponseForbidden('Advertisements unavailable.')
    if section=='deals' and not enabled('student_deals'):return HttpResponseForbidden('Student Deals unavailable.')
    if not permitted(user):return HttpResponseForbidden('Campus Life unavailable. Review current access and policies.')
    context={'screen':'campus_life','section':section,'placement_available':False,'promotion':None,'deals_enabled':enabled('student_deals'),'advertisements_enabled':enabled('advertisement_directory')}
    try:
        if section in ('notices','deals'):context.update(catalogue(user,section))
        if section=='registry':
            from cwic.student056 import registry_projection
            result=registry_projection(SimpleNamespace(user=user,query_params=request.GET))
            if result.status_code!=200:return HttpResponseForbidden('Verified academic membership and current access required.')
            context['registry']=result.data
        if section in ('deals','events','advertisements'):context['commercial_listings']=delivery.voluntary_listings(user,HOSTS[section])
        context['placement_available']=bool(section=='home' and placements_enabled() and delivery.placement_context_allowed(user,HOSTS[section]))
        if request.method=='POST':
            if not _marker_valid(request):return HttpResponseForbidden('Account changed. Reload.')
            if not context['placement_available']:return HttpResponseForbidden('Sponsored placement unavailable.')
            host=HOSTS[section];action=request.POST.get('action')
            if action=='view':
                from .placement_rules_m27b import visit_id
                context['promotion']=delivery.serve(user,host,visit_id(request.POST.get('visit')))
            elif action=='impression':
                delivery.view(user,request.POST.get('token'),placement=host)
                from django.http import JsonResponse
                return JsonResponse({'recorded':True})
            elif action in ('internal_impression','internal_click'):
                delivery.internal_interaction(user,request.POST.get('token'),host,viewed=action=='internal_impression')
                if action=='internal_click':
                    from django.shortcuts import redirect
                    return redirect('cw_billing')
                from django.http import JsonResponse
                return JsonResponse({'recorded':True})
            elif action=='cta':
                from django.http import HttpResponseRedirect
                return HttpResponseRedirect(delivery.cta(user,request.POST.get('token'),host,request.POST.get('field')))
            elif action=='click':delivery.click(user,request.POST.get('token'),placement=host);context['notice']='Interaction recorded.'
            else:return HttpResponseBadRequest('Unknown action.')
        elif context['placement_available']:
            context['promotion']=delivery.serve(user,HOSTS[section],str(uuid4()))
        fresh=user.__class__.objects.filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
        if not fresh or not permitted(fresh):return HttpResponseForbidden('Campus Life unavailable.')
        if section in ('advertisements','deals') and not enabled(HOSTS[section]):return HttpResponseForbidden('Directory unavailable.')
        if context['placement_available'] and (not placements_enabled() or not delivery.placement_context_allowed(fresh,HOSTS[section])):
            context.update(placement_available=False,promotion=None)
    except ERRORS:
        return HttpResponseBadRequest('Campus Life request unavailable. Refresh and try again.')
    return _render(request,**context)
