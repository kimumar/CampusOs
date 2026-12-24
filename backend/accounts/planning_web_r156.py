"""Private local planning: only synced metadata and allowance operation IDs cross the wire."""
import hashlib
import json
import uuid
from django.core import signing
from django.http import JsonResponse, HttpResponseForbidden
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from .student_web_r133 import student_route, _render, _form_marker, _marker_valid
from .academic_workspace_r141 import fresh_user, own_query
from .academic_sync_r98 import snapshot
from .assessment_guard_r147 import require_protected_inactive
from .academic_quota_m24 import consume, current, QuotaExceeded
from .remote_enforcement_m11_r36 import permits_feature_content
from cwic.access056 import decisions

MODES = {'mission': ('study', None), 'autopilot': ('academic_coach', 'autopilot'),
         'tomorrow': ('academic_coach', 'tomorrow_plan'), 'catch_up': ('academic_coach', 'catch_up'),
         'quick': ('study', 'quick_study'), 'rescue': ('exam_rescue', 'exam_rescue'),
         'assistant': ('academic_coach', 'autopilot')}
SALT = 'cw.local.plan.r156'


def context(user):
    owner = fresh_user(user, 'study')
    require_protected_inactive(owner)
    fresh_user(owner, 'planner'); fresh_user(owner, 'timetable')
    data = {}
    for kind in ('task', 'lecture', 'course'):
        if kind=='course' and not permits_feature_content(owner,'courses'):
            data[kind]=[];continue
        rows = list(own_query(owner, kind).filter(is_deleted=False).order_by('pk')[:101])
        if len(rows)>100: raise ValueError('More than 100 records; use Android to plan the full timetable.')
        data[kind] = [snapshot(item) for item in rows]
        if any(r.get('review_required') or r.get('deleted') or r['revision']<=0 for r in data[kind]):raise ValueError('Academic metadata needs review before planning.')
    policy_revision, config = current()
    state = decisions(owner)
    modes = [m for m,(feature,_) in MODES.items() if permits_feature_content(owner,feature)]
    result = {'account':str(owner.pk), 'epoch':str(owner.browser_security_epoch),
              'paid':bool(state['paid_access']), 'cgpa_allowed':permits_feature_content(owner,'cgpa') and permits_feature_content(owner,'courses'), 'report_allowed':permits_feature_content(owner,'academic_report'), 'policy':str(policy_revision), 'modes':modes, **data}
    witness = hashlib.sha256(json.dumps(result, sort_keys=True, separators=(',',':'), default=str).encode()).hexdigest()
    require_protected_inactive(owner)
    return owner, {**result,'witness':witness}


@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def workspace(request):
    try:
        owner, info = context(request.user)
        if request.method=='GET':
            if request.GET.get('context')=='1': return JsonResponse(info)
            minutes=request.GET.get('minutes','90'); mode=request.GET.get('mode','mission')
            if mode not in info['modes']:mode=next(iter(info['modes']),'mission')
            if not minutes.isascii() or not minutes.isdecimal() or len(minutes)>3 or not 15<=int(minutes)<=240:minutes='90'
            return _render(request, screen='planning_r156', planning=info, planning_minutes=int(minutes), planning_mode=mode)
        if not _marker_valid(request):return HttpResponseForbidden('Account changed. Reload.')
        if any(len(request.POST.getlist(k))!=1 for k in request.POST): raise ValueError('Duplicate fields')
        phase=request.POST.get('phase'); mode=request.POST.get('mode'); operation=request.POST.get('operation','')
        if mode not in info['modes'] or str(uuid.UUID(operation))!=operation:raise PermissionError('Planning mode unavailable')
        if request.POST.get('witness')!=info['witness']:return JsonResponse({'detail':'Records or access changed. Review a new plan.'},status=409)
        binding={'account':info['account'],'witness':info['witness'],'mode':mode,'operation':operation,'marker':_form_marker(request)}
        if phase=='preview':
            if set(request.POST)!={'csrfmiddlewaretoken','account_marker','phase','mode','operation','witness'}:raise ValueError('Invalid fields')
            feature,quota=MODES[mode]
            if quota:consume(owner,quota,{'local_operation':operation},required_feature=feature)
            if context(owner)[1]['witness']!=info['witness']:return JsonResponse({'detail':'Records or access changed. Review again.'},status=409)
            return JsonResponse({'token':signing.dumps(binding,salt=SALT)})
        if phase=='confirm':
            if set(request.POST)!={'csrfmiddlewaretoken','account_marker','phase','mode','operation','witness','token'}:raise ValueError('Invalid fields')
            if signing.loads(request.POST.get('token',''),salt=SALT,max_age=300)!=binding:raise PermissionError('Confirmation changed')
            if context(owner)[1]['witness']!=info['witness']:return JsonResponse({'detail':'Records or access changed. Review again.'},status=409)
            return JsonResponse({'confirmed':True})
        raise ValueError('Review required')
    except QuotaExceeded as exc:return JsonResponse({'detail':str(exc)},status=429)
    except (PermissionError,signing.BadSignature):return HttpResponseForbidden('Planning access or confirmation unavailable.')
    except (ValueError,TypeError,KeyError,OverflowError,AttributeError) as exc:return JsonResponse({'detail':str(exc)},status=400)
