"""Local-only study material workspace. No document body endpoint or upload form."""
from django.http import HttpResponseForbidden
from django.utils.crypto import salted_hmac
from django.views.decorators.http import require_GET
from .student_web_r133 import student_route, _render
from .academic_workspace_r141 import fresh_user
from django.utils import timezone


@student_route
@require_GET
def workspace(request, section='notes'):
    if section not in ('notes', 'study', 'worklife'):
        return HttpResponseForbidden('Unknown study section.')
    feature={'notes':'smart_notes','study':'study','worklife':'worklife'}[section]
    try:
        owner=fresh_user(request.user, feature)
        # The two local material workflows share one vault, so neither is an
        # indirect bypass when either material entitlement is revoked.
        if section != 'worklife':
            fresh_user(owner,'smart_notes'); fresh_user(owner,'study')
            from .assessment_guard_r147 import require_protected_inactive
            require_protected_inactive(owner)
    except PermissionError:
        return _render(request,screen='study_material_denied')
    peer_review=None
    if 'peer_circle' in request.GET or 'peer_post' in request.GET:
        if section!='notes':return HttpResponseForbidden('Review peer text in Smart Notes.')
        try:
            ids=[int(request.GET[k]) for k in ('peer_circle','peer_post')]
            if any(not 0<i<2**53 for i in ids):raise ValueError()
        except (KeyError,ValueError):return HttpResponseForbidden('Invalid material reference.')
        from cwic.collaboration import material_preview_data
        result=material_preview_data(request,*ids)
        if result.status_code!=200:return HttpResponseForbidden('Shared material unavailable.')
        peer_review=result.data
    response=_render(request,peer_review=peer_review,screen='study_material',material_section=section,
                   material_owner=str(owner.pk),material_scope=salted_hmac('cw.browser.notes.r143',str(owner.pk),algorithm='sha256').hexdigest(),
                   material_expiry=int(timezone.now().timestamp())+86400)
    try:
        fresh_user(owner,feature)
        if section!='worklife':
            fresh_user(owner,'smart_notes');fresh_user(owner,'study');require_protected_inactive(owner)
    except PermissionError:return _render(request,screen='study_material_denied')
    if peer_review is not None:
        final=material_preview_data(request,*ids)
        if final.status_code!=200 or final.data!=peer_review:return HttpResponseForbidden('Shared material changed.')
    return response
