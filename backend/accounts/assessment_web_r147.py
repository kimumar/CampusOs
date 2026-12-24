"""Same-origin browser participation; no independent score or deadline authority."""
from django.core import signing
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.http import HttpResponseBadRequest,HttpResponseForbidden
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from .student_web_r133 import student_route,_render,_marker_valid,_form_marker
from .competition_enrollment_r144 import current_user
from .campaign_views_r64 import ERRORS
from . import championship_r101 as timed,question_catalogue_m02 as bank,integrity_r151 as integrity
from .assessment_rules_r147 import number,form_answers,selection
from .academic_quota_m24 import QuotaExceeded

SALT='cw.practice.r147'

def _questions(rows):
    return [{**q,'choices':list(enumerate(q['options']))} for q in rows]

@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def practice(request):
    try:
        user=bank.require_user(request.user)
        if request.method=='POST':
            if not _marker_valid(request):return HttpResponseForbidden('Account changed. Reload.')
            token=request.POST.get('token','')
            if len(token)>4096 or request.POST.get('action')!='score' or request.POST.get('confirm')!='yes':raise ValueError('Invalid submission')
            data=signing.loads(token,salt=SALT,max_age=7200)
            if data['user']!=str(user.pk) or data['session']!=_form_marker(request):raise PermissionError('Account changed')
            answers=form_answers(request.POST,data['ids'])
            result=bank.score_shared(user,data['ids'],answers,mode=data['mode'],witness=data['witness'])
            from .revision_web_r146 import forecast_policy, current_courses
            practice_evidence=None; evidence_courses=[]
            try:
                owner, policy=forecast_policy(user)
                if policy['preview_allowed']:
                    evidence_courses=current_courses(owner)
                    if evidence_courses:
                        practice_evidence={'account':str(owner.pk),'id':salted_hmac('cw.practice.evidence.r150',token,algorithm='sha256').hexdigest(),
                            'created_at':timezone.now().isoformat(), 'results':[{'question_id':'institutional:'+str(q['id']), 'institutional_course_id':str(q['course_id']), 'course_code':q['course_code'],'topic':q['topic'],'correct':q['correct']} for q in result['results']]}
            except PermissionError:
                pass
            bank.require_user(user)
            return _render(request,screen='assessment_r147',assessment_kind='practice',result=result,practice_evidence=practice_evidence,evidence_courses=evidence_courses)
        mode=request.GET.get('mode','practice');course=number(request.GET.get('course','0'));after=number(request.GET.get('after','0'))
        limit=selection(mode,10)
        data,rows=bank.page(user,course,after,limit,mode)
        token=signing.dumps({'user':str(user.pk),'session':_form_marker(request),'ids':[q.pk for q in rows],'mode':mode,'witness':bank.fingerprint(rows)},salt=SALT)
        data['questions']=_questions(data['questions'])
        bank.require_user(user)
        return _render(request,screen='assessment_r147',assessment_kind='practice',mode=mode,course=course,token=token,**data)
    except QuotaExceeded:
        response=_render(request,screen='assessment_r147',assessment_kind='practice',error='Your shared Free allowance is exhausted. Review Plus or return after the reset.');response.status_code=429;return response
    except PermissionError:return HttpResponseForbidden('Practice unavailable during active assessments or current policy restriction.')
    except (signing.BadSignature,*ERRORS):return HttpResponseBadRequest('Question selection changed, expired or invalid. Reload the practice page.')

@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def championship(request,cid):
    if not cid or len(cid)>100:return HttpResponseBadRequest('Invalid competition.')
    try:
        user=current_user(request.user)
        c,e,uid=timed._entry(user,cid)
        if request.method=='GET':
            state=timed.student_state(cid,uid)
            if not state:raise ValueError('No timed assessment')
            # Status projection cannot leak the result or appeal internals. Start rechecks the locked policy.
            state={k:state[k] for k in ('question_count','duration_seconds','attempted','submitted','can_start','expired_with_committed_answers')}
            state['protected']=integrity.is_protected(cid)
            if state['can_start']:
                try:timed._active(c,cid)
                except ERRORS:state['can_start']=False
            return _render(request,screen='assessment_r147',assessment_kind='timed',cid=cid,title=c.payload['title'],state=state)
        if not _marker_valid(request):return HttpResponseForbidden('Account changed. Reload.')
        action=request.POST.get('action')
        if request.POST.get('action')=='integrity_event':
            from django.http import JsonResponse
            return JsonResponse(integrity.advisory(user,cid,request.POST['attempt'],request.POST['event'],request.POST['event_id'],integrity.client_binding(request)))
        if action=='integrity_recovery_request':
            integrity.request_recovery(user,cid,integrity.client_binding(request))
            return _render(request,screen='assessment_r147',assessment_kind='timed',cid=cid,title=c.payload['title'],recovery_requested=True)
        if request.POST.get('confirm')!='yes':raise ValueError('Confirm first')
        if action=='start':
            assessment=timed.start(user,cid,integrity.client_binding(request))
            return _render(request,screen='assessment_r147',assessment_kind='timed',cid=cid,title=c.payload['title'],assessment=assessment)
        if action=='submit':
            attempt=timed._single('timed_attempt',cid,uid)
            if not attempt:raise ValueError('No attempt')
            plan=timed.plan(cid)
            mapping=attempt.payload.get('transport_map')
            ids=[v['id'] for v in mapping.values()] if mapping is not None else [q['id'] for q in plan.payload['policy']['questions']]
            answers=form_answers(request.POST,ids,timed=True)
            if attempt.payload.get('integrity_policy'):
                token=request.POST.get('question','')
                if token not in ids or set(answers)-{token}:raise ValueError('Invalid current question')
                answers={token:answers.get(token)}
            result=timed.submit(user,cid,request.POST.get('attempt',''),answers,integrity.client_binding(request))
            return _render(request,screen='assessment_r147',assessment_kind='timed',cid=cid,title=c.payload['title'],submitted=result['submitted'],assessment=result.get('assessment'))
        raise ValueError('Unknown action')
    except ERRORS:return HttpResponseBadRequest('Assessment unavailable, expired or invalid. Return to Sponsored Challenges to review your status.')
