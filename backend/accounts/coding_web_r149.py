"""Same-origin coding participation and narrowly assigned staff judging."""
import json
from django.http import HttpResponseBadRequest,HttpResponseForbidden
from django.shortcuts import render,redirect
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.contrib.admin.views.decorators import staff_member_required
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from .student_web_r133 import student_route,_render,_marker_valid
from .business_views_m09 import fresh,exact_int
from .campaign_views_r64 import ERRORS
from . import coding_r149 as code,group_d_r70 as d,integrity_r151 as integrity

@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def student(request,cid):
    try:
        c,e,uid,p=code.entry(request.user,cid);ctx={'screen':'coding_r149','title':c.payload['title'],'cid':cid}
        if request.method=='GET':return _render(request,**ctx,state={**code.status(cid,uid),'protected':integrity.is_protected(cid)})
        if not _marker_valid(request):return HttpResponseForbidden('Account changed. Reload.')
        data=request.POST
        if data.get('action')=='integrity_event':
            from django.http import JsonResponse
            return JsonResponse(integrity.advisory(request.user,cid,data['attempt'],data['event'],data['event_id'],integrity.client_binding(request)))
        if data.get('action')=='integrity_recovery_request':
            integrity.request_recovery(request.user,cid,integrity.client_binding(request))
            return _render(request,**ctx,recovery_requested=True)
        if data.get('confirm')!='yes' or any(len(v)!=1 for _,v in data.lists()):raise ValueError('Confirm a single submission')
        action=data.get('action')
        if action=='start':return _render(request,**ctx,assessment=code.start(request.user,cid,integrity.client_binding(request)))
        if action=='submit':
            fields={f'output_{i}' for i in range(len(p.payload['policy']['outputs']))}
            if set(data)-fields-{'action','account_marker','csrfmiddlewaretoken','confirm','attempt','source'}:raise ValueError('Unexpected fields')
            code.submit(request.user,cid,data['attempt'],data['source'],[data.get(f'output_{i}','') for i in range(len(fields))],integrity.client_binding(request))
        elif action=='appeal':code.appeal(request.user,cid,data['reason'])
        else:raise ValueError('Unknown action')
        return redirect('cw_student_coding_r149',cid=cid)
    except ERRORS:return HttpResponseBadRequest('Coding assessment unavailable or invalid. Review current status.')

@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def judging(request,cid):
    if not fresh(request):return HttpResponseForbidden('Fresh staff MFA required.')
    try:
        p=code.plan(cid);c=d.campaign(cid)
        if request.user.is_superuser:
            if request.method!='GET' or not p:return HttpResponseForbidden()
            identity=request.GET.get('appeal','')
            a=code.svc.latest('coding_appeal',identity)
            if not a or a.payload['campaign']!=cid:return HttpResponseForbidden('Select an appeal from Owner Control.')
            sub=d.events('coding_submission',cid).get(pk=a.payload['submission']);data=code.checked_submission(cid,sub,p);votes,decision,_=code.review_rows(cid,sub,p)
            return render(request,'accounts/coding_review_r149.html',{'title':c.payload['title'],'role':'owner appeal read-only','prompt':p.payload['policy']['prompt'],'rubric':p.payload['policy']['rubric'],'rows':[{'pk':sub.pk,'source':data['source'],'votes':list(votes.values()),'decision':decision,'appeal_reason':a.payload['reason']}],'owner_read':True})
        actor=code.staff(request.user);uid=str(actor.pk)
        if d.events('entrant',cid).filter(payload__entrant=uid).exists():return HttpResponseForbidden()
        if not p or uid not in p.payload['policy']['judges']+[p.payload['policy']['arbiter']] or d.events('final_result',cid).exists() or c.payload['state'] not in ('approved','closed','paused') or timezone.now()<parse_datetime(c.payload['ends_at']):return HttpResponseForbidden()
        policy=p.payload['policy'];role='arbiter' if uid==policy['arbiter'] else 'judge'
        if request.method=='POST':
            if request.POST.get('attested')!='yes' or len(request.POST.get('values',''))>100:raise ValueError('Independent review attestation required')
            code.review(actor,cid,exact_int(request.POST['submission']),request.POST['digest'],json.loads(request.POST['values']),request.POST['reason'],request.POST['review_digest'])
            return redirect('cw_coding_judging_r149',cid=cid)
        rows=[];sid=exact_int(request.GET.get('submission','0'))
        for s in d.events('coding_submission',cid).filter(pk__gt=sid).order_by('pk')[:10]:
            data=code.checked_submission(cid,s,p);votes,decision,_=code.review_rows(cid,s,p)
            if role=='judge' and uid not in votes or role=='arbiter' and len(votes)==2 and decision is None and code.rules.resolve(policy,votes) is None:
                rows.append({'pk':s.pk,'digest':s.payload['digest'],'source':data['source'],'votes':list(votes.values()) if role=='arbiter' else []})
        next_id=d.events('coding_submission',cid).filter(pk__gt=sid).order_by('pk').values_list('pk',flat=True)[:10];next_id=list(next_id)
        return render(request,'accounts/coding_review_r149.html',{'title':c.payload['title'],'role':role,'prompt':policy['prompt'],'rubric':policy['rubric'],'rows':rows,'next_id':next_id[-1] if len(next_id)==10 else None})
    except ERRORS:return HttpResponseBadRequest('Review unavailable or invalid.')
