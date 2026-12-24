"""CSRF-protected Owner Control configuration and typed confirmation interface."""
import json
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist,ValidationError
from django.db import IntegrityError
from django.http import HttpResponseForbidden,HttpResponseBadRequest
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from .executive_rules_r175 import owner_allowed
from .business_views_m09 import fresh
from .executive_views_r175 import mfa
from .executive_actions_r176 import preview,execute,snapshot,EXECUTABLE
from .executive_action_rules_r176 import ACTIONS
SCALAR=('university_ad','listing_rate','listing_commission','availability','payments')

def unique_pairs(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Duplicate field')
        result[key]=value
    return result

@never_cache
@csrf_protect
@require_http_methods(['GET','POST'])
def workspace(request):
    if not settings.CWIC_CANDIDATE_ENABLED or not owner_allowed(request.user) or not mfa(request):return HttpResponseForbidden('Owner authorization required')
    local_console=request.META.get('REMOTE_ADDR') in ('127.0.0.1','::1')
    action=request.GET.get('action','university_ad');proposal=None;result=None;error=None
    args={};reason=''
    if request.method=='POST':
        try:
            if len(request.body)>100000:raise ValueError('Request too large')
            if request.POST.get('mode')=='execute':
                result=execute(request.user,request.session.session_key or '',request.POST.get('token',''),confirmed=request.POST.get('confirm')=='yes',fresh_mfa=lambda:fresh(request),local_console=local_console)
            elif request.POST.get('mode')=='recommend':
                action=request.POST['action'];reason=request.POST['reason']
                if action in SCALAR:
                    _,current=snapshot(action,{})
                    args={k:(request.POST['setting_'+k]=='true' if type(v) is bool else int(request.POST['setting_'+k])) for k,v in current.items()}
                    if any(type(v) is bool and request.POST['setting_'+k] not in ('true','false') for k,v in current.items()):raise ValueError('Explicit boolean required')
                else:args=json.loads(request.POST['arguments'],object_pairs_hook=unique_pairs)
                proposal=preview(request.user,request.session.session_key or '',action,args,reason,local_console=local_console)
            else:raise ValueError('Unsupported mode')
        except (ValueError,KeyError,TypeError,PermissionError,ObjectDoesNotExist,ValidationError,IntegrityError):error='Request refused. Check the current values, confirmation, permissions and fresh MFA.'
    if action not in ACTIONS:return HttpResponseBadRequest('Unknown action')
    if request.method=='GET' and action in ('university_ad','listing_rate','listing_commission','placement','availability','business','payments','ai_transition','internal_promotion','capacity','support_policy'):
        _,args=snapshot(action,{})
    if request.method=='GET' and action=='support_draft' and 'ticket' in request.GET and fresh(request):
        from .business_views_m09 import exact_int
        from .models import SupportTicket
        try:
            ticket=SupportTicket.objects.get(pk=exact_int(request.GET['ticket']),is_resolved=False)
            args={'ticket':ticket.pk,'body':''}
        except (ValueError,ObjectDoesNotExist):return HttpResponseBadRequest('Current unresolved ticket required')
    from .staff_lifecycle_r177 import owner_rows
    from cwic.models import DomainEvent
    from .campaigns_r64 import PREFIX
    drafts=DomainEvent.objects.filter(kind=PREFIX+'executive_private_draft_r176',payload__actor=str(request.user.pk),payload__type=action).order_by('-pk')[:30] if action in ('support_draft','competition_draft') and fresh(request) else []
    from .payment_control_r176 import readiness
    return render(request,'accounts/executive_actions_r176.html',{'payment_readiness':readiness() if action=='payments' else None,'staff_rows':owner_rows(request.user) if action=='staff' else [],'drafts':drafts if action in ('support_draft','competition_draft') else [],'scalar_fields':[{ 'key':k,'value':v,'boolean':type(v) is bool} for k,v in args.items()] if action in SCALAR else [],'actions':ACTIONS,'executable':EXECUTABLE,'action':action,'args':json.dumps(args,indent=2,ensure_ascii=False),'reason':reason,'proposal':proposal,'proposed_json':json.dumps(proposal['proposed'],indent=2,ensure_ascii=False) if proposal else '', 'before_json':json.dumps(proposal.get('before',{}),indent=2,ensure_ascii=False) if proposal else '', 'result':result,'error':error},status=400 if error else 200)
