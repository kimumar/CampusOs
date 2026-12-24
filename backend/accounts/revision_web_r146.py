"""Private browser recall workspace. No note, answer, or backup upload endpoint."""
from django.http import HttpResponseForbidden, JsonResponse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.http import require_GET
from .student_web_r133 import student_route, _render
from .academic_workspace_r141 import fresh_user, own_query
from .academic_sync_r98 import snapshot
from .remote_enforcement_m11_r36 import permits_feature_content
from .academic_quota_m24 import current
from cwic.access056 import decisions

FEATURES = {'recall':'recall','mastery':'academic_coach','mistakes':'exam_rescue'}


def forecast_policy(user):
    from .assessment_guard_r147 import require_inactive
    owner, policy = revision_policy(user, 'mastery')
    fresh_user(owner, 'academic_report')
    require_inactive(owner)
    return owner, policy


def revision_policy(user, section):
    if section not in FEATURES:
        raise PermissionError('Unknown revision section')
    owner = fresh_user(user, FEATURES[section])
    from .assessment_guard_r147 import require_protected_inactive
    require_protected_inactive(owner)
    fresh_user(owner, 'study')
    # The shared local vault contains recall records; do not bypass a recall switch.
    fresh_user(owner, 'recall')
    state = decisions(owner)
    _, config = current()
    return owner, {'unlimited': bool(state['paid_access']),
                   'preview_allowed': permits_feature_content(owner,FEATURES[section]),
                   'history_days': None if state['paid_access'] else config['insight_history_days']}


def current_courses(owner):
    courses=[]
    if permits_feature_content(owner,'courses'):
        for row in own_query(owner,'course').filter(is_deleted=False).order_by('pk')[:100]:
            item=snapshot(row)
            if not item.get('deleted') and not item.get('review_required') and item['revision']>0:
                courses.append({'id':item['id'],'code':item['payload']['code'],'title':item['payload']['title']})
    return courses


@student_route
@require_GET
def workspace(request, section='recall'):
    try:
        owner, policy = revision_policy(request.user, section)
    except PermissionError:
        return HttpResponseForbidden('Revision access unavailable.')
    if request.GET.get('document_scope') == '1':
        # Same account and existing recall/study/notes authorization. No
        # document identifiers, contents, queries or originals reach Django.
        if section != 'recall':
            return HttpResponseForbidden('Document practice unavailable.')
        try:
            fresh_user(owner, 'smart_notes')
            courses = current_courses(owner)
            latest, latest_policy = revision_policy(owner, 'recall')
            fresh_user(latest, 'smart_notes')
            if latest.pk != owner.pk or latest_policy != policy or current_courses(latest) != courses:
                raise PermissionError('Document practice access changed.')
        except PermissionError:
            return HttpResponseForbidden('Document practice unavailable.')
        response = JsonResponse({'account': str(latest.pk), 'scope': salted_hmac('cw.browser.notes.r143', str(latest.pk), algorithm='sha256').hexdigest(), 'course_ids': [c['id'] for c in courses]})
        response['Cache-Control'] = 'no-store'
        return response
    if request.GET.get('forecast_policy')=='1':
        if section!='mastery':
            return HttpResponseForbidden('Forecast unavailable.')
        try:
            owner, forecast=forecast_policy(owner)
        except PermissionError:
            return HttpResponseForbidden('Forecast unavailable.')
        if not forecast['preview_allowed']:
            return HttpResponseForbidden('Forecast unavailable.')
        response=JsonResponse({'account':str(owner.pk),'history_days':forecast['history_days'],'unlimited':forecast['unlimited'],'course_ids':[c['id'] for c in current_courses(owner)]})
        try:
            _, latest=forecast_policy(owner)
            if latest!=forecast:raise PermissionError()
        except PermissionError:return HttpResponseForbidden('Forecast unavailable.')
        return response
    forecast_allowed=False
    if section=='mastery':
        try:
            _, forecast=forecast_policy(owner)
            forecast_allowed=forecast['preview_allowed']
        except PermissionError:
            pass
    courses=current_courses(owner)
    try:
        limit=int(request.GET.get('preview_limit','40'))
        if not 1<=limit<=40:raise ValueError()
    except (ValueError,TypeError):limit=3
    response=_render(request, screen='revision_r146', revision_section=section,
                   revision_owner=str(owner.pk), revision_scope=salted_hmac('cw.browser.revision.r146',str(owner.pk),algorithm='sha256').hexdigest(),
                   revision_expiry=int(timezone.now().timestamp())+86400,
                   forecast_allowed=forecast_allowed,revision_unlimited=policy['unlimited'], revision_days=policy['history_days'],
                   revision_preview_allowed=policy['preview_allowed'],revision_preview_limit=min(limit,40 if policy['unlimited'] else 3),revision_courses=courses)
    from .assessment_guard_r147 import require_protected_inactive
    try:
        _, latest=revision_policy(owner,section)
        if latest!=policy:raise PermissionError()
        require_protected_inactive(owner)
    except PermissionError:return HttpResponseForbidden('Revision access unavailable.')
    return response
