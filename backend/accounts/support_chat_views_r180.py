from rest_framework.decorators import api_view,permission_classes,throttle_classes,parser_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import Throttled
from cwic.academic_assistant_views_r90 import GenerationJSONParser
from .support_views import SupportRateThrottle
from . import support_chat_r180 as service

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
@parser_classes([GenerationJSONParser])
def chat(request):
    def private(data,status=200):
        response=Response(data,status=status);response['Cache-Control']='private, no-store';return response
    try:
        if request.method=='GET':
            query=request.query_params
            if set(query)-{'ticket','before'} or len(query)>1 or any(len(query.getlist(k))!=1 for k in query):raise ValueError('Invalid support view')
            if 'ticket' in request.query_params:return private(service.thread(request.user,int(request.query_params['ticket'])))
            return private(service.cases(request.user,int(request.query_params['before']) if 'before' in request.query_params else None))
        d=request.data
        if type(d) is not dict:raise ValueError('Invalid support request')
        a=d.get('action');key=request.headers.get('Idempotency-Key')
        if a in ('start','reply','escalate','resolve','reopen','optional_help'):
            throttle=SupportRateThrottle()
            if not throttle.allow_request(request,None):raise Throttled(wait=throttle.wait())
        if a=='start' and set(d)=={'action','topic','message'}:return private(service.start(request.user,d['topic'],d['message'],key),201)
        if a=='reply' and set(d)=={'action','ticket','message'}:return private(service.reply(request.user,d['ticket'],d['message'],key))
        if a=='escalate' and set(d)=={'action','ticket'}:return private(service.escalate(request.user,d['ticket']))
        if a in ('resolve','reopen') and set(d)=={'action','ticket'}:return private(service.lifecycle(request.user,d['ticket'],a,key))
        if a=='optional_help' and set(d)=={'action','ticket','feature','consent'} and d['consent'] is True:
            def current():
                from django.utils import timezone
                from rest_framework_simplejwt.exceptions import TokenError
                from rest_framework.exceptions import AuthenticationFailed,PermissionDenied
                try:
                    auth=request.successful_authenticator;token=request.auth
                    if not hasattr(auth,'get_user') or not hasattr(token,'check_exp'):return False
                    token.check_exp(current_time=timezone.now())
                    return auth.get_user(token).pk==service.student(request.user).pk
                except (TokenError,AuthenticationFailed,PermissionDenied,PermissionError,ValueError,TypeError):return False
            return private(service.optional_help(request.user,d['ticket'],d['feature'],key,current))
        raise ValueError('Invalid support request')
    except PermissionError:return private({'detail':'Support ticket unavailable'},403)
    except (TypeError,ValueError,OverflowError):return private({'detail':'Check the support request or refresh the thread.'},400)
