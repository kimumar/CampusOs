"""Same-origin Opportunities workspace. Reuse mobile catalogue and tracking services."""
from types import SimpleNamespace
from urllib.parse import urlencode
from django.http import HttpResponseBadRequest, HttpResponseForbidden, HttpResponseNotFound
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST
from cwic.access056 import allowed
from cwic.career_pipeline_m04 import OPPORTUNITY_CATEGORIES
from cwic.views import opportunity_catalogue, opportunity_detail_data
from cwic.community052 import application_data
from cwic.completion055 import opportunity_match_data
from cwic.ecosystem055n import recommendation_data
from .student_web_r133 import student_route, _render, _marker_valid
from .student_web_rules_r133 import public_https_link
from .remote_enforcement_m11_r36 import pending_required
from .remote_enforcement_rules_r36 import feature_legal_keys

STATES=('saved','preparing','applied','accepted','rejected','withdrawn')


def _gate(request):
    current=request.user.__class__.objects.filter(pk=request.user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if current is None or not allowed(current,'opportunities'):
        result=_render(request,screen='opportunity_locked');result.status_code=403;return result
    if pending_required(current,feature_legal_keys('opportunities')):
        result=_render(request,screen='opportunity_legal');result.status_code=403;return result
    return None


def _result(response):
    if response.status_code==403:return HttpResponseForbidden('Access changed. Reload your workspace.')
    if response.status_code==404:return HttpResponseNotFound('Listing unavailable.')
    if response.status_code!=200:return HttpResponseBadRequest('Invalid request.')
    return None


@student_route
@require_GET
def opportunities(request):
    denied=_gate(request)
    if denied is not None:return denied
    mode=request.GET.get('mode','browse')
    if mode not in ('browse','saved','recommended'):return HttpResponseBadRequest('Invalid section.')
    # Only catalogue parameters reach shared services; no publisher requests.
    filters={'q':request.GET.get('q',''),'category':request.GET.get('category','')}
    cursor=request.GET.get('cursor')
    if cursor is not None:filters['cursor']=cursor
    proxy=SimpleNamespace(user=request.user,query_params=filters,method='GET')
    response={'browse':opportunity_catalogue,'saved':application_data,'recommended':recommendation_data}[mode](proxy)
    error=_result(response)
    if error is not None:return error
    data=response.data
    next_query=urlencode({**filters,'mode':mode,'cursor':data['next_cursor']}) if data.get('next_cursor') is not None else ''
    denied=_gate(request)
    if denied is not None:return denied
    return _render(request,screen='opportunities',mode=mode,filters=filters,categories=sorted(OPPORTUNITY_CATEGORIES),results=data['results'],next_query=next_query,notice=data.get('notice',''),states=STATES)


@student_route
@require_GET
def opportunity_detail(request,pk):
    denied=_gate(request)
    if denied is not None:return denied
    proxy=SimpleNamespace(user=request.user,query_params={})
    response=opportunity_detail_data(proxy,pk)
    error=_result(response)
    if error is not None:return error
    item=dict(response.data);item['source_url']=public_https_link(item.get('source_url'))
    match=opportunity_match_data(proxy,pk)
    error=_result(match)
    if error is not None:return error
    from cwic.models import OpportunityApplication
    tracked=OpportunityApplication.objects.filter(user=request.user,opportunity_id=pk).values_list('status',flat=True).first()
    denied=_gate(request)
    if denied is not None:return denied
    return _render(request,screen='opportunity_detail',opportunity=item,match=match.data,tracked=tracked,states=STATES)


@student_route
@csrf_protect
@require_POST
def opportunity_track(request,pk):
    denied=_gate(request)
    if denied is not None:return denied
    if not _marker_valid(request):return HttpResponseForbidden('Account changed. Reload.')
    state=request.POST.get('status')
    if state not in STATES:return HttpResponseBadRequest('Invalid tracking status.')
    response=application_data(SimpleNamespace(user=request.user,method='POST',data={'id':pk,'status':state,'preserve_existing':False}))
    error=_result(response)
    if error is not None:return error
    from django.urls import reverse
    return redirect(reverse('cw_student_opportunities_r137')+'?mode=saved') if request.POST.get('from_saved')=='1' else redirect('cw_student_opportunity_detail_r137',pk=pk)
