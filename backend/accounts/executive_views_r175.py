"""Private owner-only browser entry. No student URL and no write endpoints."""
import json
from django.conf import settings
from django.http import HttpResponseForbidden, JsonResponse, HttpResponseBadRequest, Http404
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from .executive_rules_r175 import TOOLS, Denied, owner_allowed
from .executive_read_r175 import investigate


def mfa(request):
    if not settings.CW_OWNER_MFA_REQUIRED:return True
    from cwic.models import OwnerMFA
    from cwic.owner_mfa055d import verified
    return verified(request,OwnerMFA.objects.filter(user=request.user).first())


@never_cache
@require_GET
def workspace(request):
    if not owner_allowed(request.user) or not mfa(request):return HttpResponseForbidden('Owner authorization required')
    if not settings.CWIC_CANDIDATE_ENABLED:raise Http404()
    report=None; error=None
    fields=set(request.GET)
    if fields:
        if any(len(request.GET.getlist(k))!=1 for k in fields) or fields-{'tool','days','campaign','question','subscribers','months','format'} or request.GET.get('format','html') not in ('html','json'):
            return HttpResponseBadRequest('Invalid investigation parameters')
        raw={k:v for k,v in request.GET.items() if k!='format'}
        for k in ('days','subscribers','months'):
            if k in raw:
                val=raw[k]
                if not val.isascii() or not val.isdigit() or len(val)>6:return HttpResponseBadRequest('Invalid numeric parameter')
                raw[k]=int(val)
        try:report=investigate(request.user,raw,mfa_check=lambda:mfa(request))
        except PermissionError:return HttpResponseForbidden('Owner authorization required')
        except Denied as exc:error=str(exc)
        if request.GET.get('format')=='json':
            return JsonResponse(report if report is not None else {'error':error},status=200 if report is not None else 400)
    from .owner_navigation056 import available
    from django.urls import reverse,NoReverseMatch
    board_url=None
    if report:
        board=next((b for b in available(settings.CWIC_CANDIDATE_ENABLED,settings.CW_OWNER_MFA_REQUIRED,settings.CW_TRUST_ENABLED) if b.key==report['board']),None)
        if board:
            try:board_url=reverse(board.route,args=board.args)
            except NoReverseMatch:pass
    from .supervision_r179 import latest_supervision,review_queue
    from .business_views_m09 import fresh
    from cwic.models import OperationRun
    overview=latest_supervision() if not fields else {}
    exceptional=OperationRun.objects.filter(task='finance_exception_monitor').values_list('summary',flat=True).first() if not fields else None
    queue=review_queue(request.user) if not fields and fresh(request) else []
    return render(request,'accounts/executive_r175.html',{'overview':overview,'exceptional':(exceptional or {}).get('supervision_r179'),'review_queue':queue,'tools':TOOLS.items(),'report':report,'error':error,'board_url':board_url,'report_json':json.dumps(report['data'],indent=2,ensure_ascii=False) if report else ''},status=400 if error else 200)
