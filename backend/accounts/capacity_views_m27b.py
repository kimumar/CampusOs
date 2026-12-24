"""Owner-only prospective compute and shared placement controls."""
import json
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseForbidden
from django.shortcuts import render,redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from cwic.capacity_m27b import snapshot,publish,activate_targets
from . import placement_policy_m27b as placements
from .owner_views056 import owner
from .models import StudentUser
from .business_views_m09 import fresh,exact_int

@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def control(request):
    def current_owner():
        return owner(request) and StudentUser.objects.filter(pk=request.user.pk,is_active=True,is_staff=True,is_superuser=True).exists()
    if not current_owner():return HttpResponseForbidden()
    notice=''
    if request.method=='POST':
        if not fresh(request):return HttpResponseForbidden('Fresh owner MFA required.')
        p=request.POST
        try:
            raw=p['policy']
            if len(raw)>8192:raise ValueError('Policy exceeds limit')
            if p['action']=='compute':publish(request.user,exact_int(p['expected']),json.loads(raw),p['reason'])
            elif p['action']=='targets':publish(request.user,exact_int(p['expected']),None,p['reason'],targets=json.loads(raw))
            elif p['action']=='activate_targets':
                if raw!='ACTIVATE REVIEWED TARGETS':raise ValueError('Explicit activation confirmation required')
                activate_targets(request.user,exact_int(p['expected']),p['reason'])
            elif p['action']=='placements':placements.publish(request.user,exact_int(p['expected']),json.loads(raw),p['reason'])
            else:raise ValueError('Unknown policy')
            return redirect('cw_owner_capacity_m27b')
        except (ValueError,TypeError,KeyError,PermissionError,OSError,RuntimeError):notice='Policy rejected. Review revision, fields and authorization.'
    capacity=snapshot();revision,placement=placements.current()
    response=render(request,'accounts/capacity_m27b.html',{'capacity':capacity,'compute_json':json.dumps(capacity['policy'],indent=2),'targets_json':json.dumps(capacity['targets'],indent=2),'placement_json':json.dumps(placement,indent=2),'placement_revision':revision,'notice':notice})
    if not current_owner():return HttpResponseForbidden()
    return response
