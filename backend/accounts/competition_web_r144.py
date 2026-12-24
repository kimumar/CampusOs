"""Student enrollment, achievement history and league views; owner writes stay in the MFA portal."""
from django.http import HttpResponseBadRequest,HttpResponseForbidden
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from .student_web_r133 import student_route,_render,_marker_valid
from .competition_enrollment_r144 import listing,current_user
from .campaign_views_r64 import ERRORS
from .business_views_m09 import exact_int
from . import group_d_r70 as d


@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def workspace(request):
    try:u=current_user(request.user)
    except PermissionError:return HttpResponseForbidden('Verified campus access required.')
    if request.method=='POST':
        if not _marker_valid(request):return HttpResponseForbidden('Account changed. Reload.')
        p=request.POST
        if p.get('action')!='join' or p.get('consent')!='yes':return HttpResponseBadRequest('Review the competition terms and confirm enrollment.')
        cid=p.get('id','');team=p.get('team','');expected=p.get('revision','')
        if not cid or len(cid)>100 or len(team)>100 or not expected or len(expected)>64:return HttpResponseBadRequest('Invalid enrollment request.')
        try:d.join(u,cid,team,expected=expected,integrity_ack=p.get('integrity_ack',''))
        except ERRORS:return HttpResponseBadRequest('Enrollment rejected. Reload and review current eligibility, roster and terms.')
        return redirect('cw_student_competitions_r144')
    try:
        offset=exact_int(request.GET.get('offset','0'));view=request.GET.get('view','competitions')
        if view=='history':
            from .award_history_r157 import history
            data={'history':history(u,offset),'award_view':'history'}
        elif view=='league':
            from .league_r105 import public_rows
            seasons,next_offset=public_rows(5,offset)
            data={'seasons':seasons,'next_offset':next_offset,'award_view':'league'}
        elif view=='competitions':data=listing(u,offset)
        else:raise ValueError('Unknown competition view')
    except ERRORS:return HttpResponseBadRequest('Competition page unavailable.')
    return _render(request,screen='competitions',**data)
