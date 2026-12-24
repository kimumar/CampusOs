"""Private same-origin student support, reusing the mobile ticket service.
No academic quota, additional worker, staff privilege or inference.
"""
from uuid import uuid4
from importlib import import_module
from django.conf import settings
from django.contrib.auth import SESSION_KEY, HASH_SESSION_KEY
from django.http import HttpResponseBadRequest, HttpResponseForbidden, HttpResponseRedirect, HttpResponse
from django.urls import reverse
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from .student_web_r133 import student_route, _marker_valid, _render
from .support_views import SupportRateThrottle
from .support_rules_r180 import TOPICS
from . import support_chat_r180 as service


def current_session(request):
    user=service.student(request.user)
    key=request.session.session_key
    if not key:raise PermissionError('Session unavailable')
    stored=import_module(settings.SESSION_ENGINE).SessionStore(session_key=key).load()
    if str(stored.get(SESSION_KEY,''))!=str(user.pk) or not constant_time_compare(stored.get(HASH_SESSION_KEY,''),user.get_session_auth_hash()):
        raise PermissionError('Session changed')
    return user


def integer(value):
    if type(value) is not str or not 1<=len(value)<=19 or not value.isascii() or not value.isdigit():raise ValueError('Invalid case')
    n=int(value)
    if not 0<n<2**63:raise ValueError('Invalid case')
    return n


@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def workspace(request):
    try:
        actor=current_session(request)
        if request.method=='POST':
            if not _marker_valid(request):raise PermissionError('Account changed')
            if int(request.META.get('CONTENT_LENGTH') or '0')>16384:raise ValueError('Request too large')
            action=request.POST.get('action')
            fields={'csrfmiddlewaretoken','account_marker','action'}
            permitted={'start':{'topic','message','request_id'},'reply':{'ticket','message','request_id'},'escalate':{'ticket'},'resolve':{'ticket','request_id'},'reopen':{'ticket','request_id'},'optional_help':{'ticket','request_id','feature','consent'}}
            if action not in permitted or set(request.POST)!=fields|permitted[action] or any(len(request.POST.getlist(k))!=1 for k in request.POST):raise ValueError('Invalid support action')
            if action in ('start','reply','escalate','resolve','reopen','optional_help'):
                throttle=SupportRateThrottle()
                if not throttle.allow_request(request,None):
                    response=HttpResponse('Too many support requests. Retry later.',status=429)
                    response['Retry-After']=str(max(1,int(throttle.wait() or 1)+1));return response
            if action=='start':result=service.start(actor,request.POST['topic'],request.POST['message'],request.POST['request_id'])
            elif action=='reply':result=service.reply(actor,integer(request.POST['ticket']),request.POST['message'],request.POST['request_id'])
            elif action in ('resolve','reopen'):result=service.lifecycle(actor,integer(request.POST['ticket']),action,request.POST['request_id'])
            elif action=='optional_help':
                if request.POST['consent']!='yes':raise ValueError('Explicit consent required')
                result=service.optional_help(actor,integer(request.POST['ticket']),request.POST['feature'],request.POST['request_id'],lambda:current_session(request).pk==actor.pk and _marker_valid(request))
            else:result=service.escalate(actor,integer(request.POST['ticket']))
            current_session(request)
            return HttpResponseRedirect(reverse('cw_student_support_r182')+'?ticket='+str(result['id']))
        if set(request.GET)-{'ticket','before'} or ('ticket' in request.GET and 'before' in request.GET) or any(len(request.GET.getlist(k))!=1 for k in request.GET):raise ValueError('Invalid support view')
        ticket=service.thread(actor,integer(request.GET['ticket'])) if 'ticket' in request.GET else None
        cases=service.cases(actor,integer(request.GET['before']) if 'before' in request.GET else None) if ticket is None else None
        current_session(request)
        return _render(request,screen='support_r182',support_ticket=ticket,support_cases=cases,support_topics=tuple(TOPICS),support_request_id=str(uuid4()))
    except PermissionError:return HttpResponseForbidden('Support case unavailable.')
    except (ValueError,TypeError,OverflowError):return HttpResponseBadRequest('Invalid support request. Return to Chat Support and retry.')
