"""CSRF-protected finalist review and participation interfaces; no result authorization."""
import json
from django.http import HttpResponseBadRequest,HttpResponseForbidden
from django.shortcuts import render,redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from django.contrib.admin.views.decorators import staff_member_required
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from .student_web_r133 import student_route,_marker_valid,_form_marker
from .competition_enrollment_r144 import current_user
from .campaign_views_r64 import ERRORS
from .business_views_m09 import fresh,exact_int
from .owner_views056 import owner
from . import finalist_r153 as f,integrity_r151 as integrity,group_d_r70 as d
from .auth_throttles import browser_admit,password_verified,DeviceSecurityThrottle
from .auth_input_r106 import password_value


@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def student(request,cid):
    try:
        user=current_user(request.user);status=f.status(cid,str(user.pk))
        if not status:return HttpResponseForbidden('No assigned finalist verification.')
        if request.method=='POST':
            if not _marker_valid(request):return HttpResponseForbidden('Account changed.')
            p=request.POST
            if p.get('case')!=status['id']:raise ValueError('Case changed')
            if p.get('action')=='ack':
                adapter,wait=browser_admit(request,DeviceSecurityThrottle,email=user.email,password=True)
                if wait:return HttpResponseBadRequest('Reauthentication temporarily unavailable.')
                password=p.get('password')
                if not password_value(password) or not user.has_usable_password() or not user.check_password(password):return HttpResponseForbidden('Fresh authentication required. Linked-provider users can use the supported mobile sign-in method.')
                password_verified(adapter)
                f.acknowledge(user,cid,status['id'],integrity.client_binding(request))
            elif p.get('action')=='appeal':f.appeal(user,cid,status['id'],p['reason'])
            else:raise ValueError('Unknown action')
            return redirect('cw_finalist_student_r153',cid=cid)
        return render(request,'accounts/finalist_student_r153.html',{'title':d.campaign(cid).payload['title'],'status':status,'form_marker':_form_marker(request),'browser_access':request.cw_browser_access})
    except ERRORS:return HttpResponseBadRequest('Verification or appeal unavailable. Contact the organizer.')


@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def review(request,cid):
    if not fresh(request):return HttpResponseForbidden('Fresh staff MFA required.')
    try:
        a=request.user;f.open_competition(cid);uid=str(a.pk);is_owner=owner(request)
        if not is_owner:f.coding.staff(a)
        p=request.POST
        if request.method=='POST':
            action=p.get('action')
            if action=='assign' and is_owner:
                if len(p['tasks'])>7000:raise ValueError('Challenge too large')
                f.assign(a,cid,p['entrant'],p['reviewer'],p['appeal_reviewer'],json.loads(p['tasks']),p['review_digest'],exact_int(p['duration']))
            elif action=='start' and not is_owner:f.start(a,cid,p['case'],exact_int(p['expected']))
            elif action=='release' and not is_owner:f.release(a,cid,p['case'],exact_int(p['expected']))
            elif action=='decide' and not is_owner:
                e=f.get_case(cid,p['case']);checks={key:p.get('check_'+key)=='yes' for key in e.payload['challenge']['rubric']}
                f.decide(a,cid,p['case'],exact_int(p['expected']),checks,p['reason'],p['review_digest'],p.get('supervised')=='yes')
            elif action=='resolve' and not is_owner:f.resolve(a,cid,p['case'],exact_int(p['expected']),p['reason'],p['review_digest'],p['decision'])
            else:raise PermissionError('Action unavailable')
            return redirect('cw_finalist_review_r153',cid=cid)
        query=d.events(f.CASE,cid).order_by('pk')
        if not is_owner:
            from django.db.models import Q
            query=query.filter(Q(payload__reviewer=uid)|Q(payload__appeal_reviewer=uid))
        after=exact_int(request.GET.get('after','0'));rows=[]
        for row in query.filter(pk__gt=after)[:11]:
            e=f.get_case(cid,row.payload['identity']);case=e.payload['identity'];s=f.one(f.START,cid,case);ack=f.one(f.ACK,cid,case);released=f.one(f.RELEASE,cid,case);v=f.one(f.DECISION,cid,case);appeal=f.one(f.APPEAL,cid,case);resolution=f.one(f.RESOLUTION,cid,case)
            role='owner' if is_owner else 'reviewer' if uid==e.payload['reviewer'] else 'appeal_reviewer'
            if not is_owner:f.assigned(a,cid,e,role)
            # Do not transport task text before a supervised, reauthenticated session.
            tasks=e.payload['challenge']['tasks'] if role=='reviewer' and s and ack and released and not v and timezone.now()<parse_datetime(s.payload['deadline']) else {}
            signals=[]
            if role!='owner' and request.GET.get('signals')==case:
                signals=integrity.finalist_signals(cid,e.payload['entrant'])
            rows.append({'pk':row.pk,'id':case,'entrant':e.payload['entrant'],'role':role,'start':s,'ack':ack,'released':released,'decision':v,'appeal':appeal,'resolution':resolution,'tasks':tasks,'rubric':e.payload['challenge']['rubric'],'signals':signals})
        required=[];mode=''
        if is_owner:
            result=d.adjudication(cid);required=sorted(set(f.required_entrants(cid,result))|integrity.flagged_entrants(cid));mode,_=f.mode_prompts(cid)
        return render(request,'accounts/finalist_review_r153.html',{'title':d.campaign(cid).payload['title'],'is_owner':is_owner,'mode':mode,'required':required,'rows':rows[:10],'after':after,'next_after':rows[9]['pk'] if len(rows)>10 else None})
    except ERRORS:return HttpResponseBadRequest('Finalist review rejected or unavailable.')
