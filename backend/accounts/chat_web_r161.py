"""Browser Campus AI: session-bound same-origin JSON; no chat history upload."""
import http.client
from cwic.adaptive_compute_rules_m35a import InferenceQueueError
from importlib import import_module
from django.conf import settings
from django.contrib.auth import SESSION_KEY,HASH_SESSION_KEY
from django.http import JsonResponse,HttpResponseForbidden
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from django.utils.crypto import constant_time_compare,salted_hmac
from django.db import DatabaseError
from rest_framework.exceptions import APIException,PermissionDenied
from cwic.chat_service_r161 import owner,status,turn,ChatLimit,delivery_authorizer,result_delivery_authorized
from cwic.inference_budget_r158 import QuotaDenied
from cwic.inference_gateway_r136 import AdmissionDenied
from cwic.ai_quota_m25b import CoreQuotaExceeded,GenerationQuotaExceeded,QuotaReplay,QuotaStateError
from cwic.generation_request_r129 import decode_request,MAX_REQUEST
from cwic.academic_assistant_views_r90 import readiness
from .generation_web_r158 import permitted as generation_permitted
from .student_web_r133 import student_route,_render,_form_marker
from .support_views import SupportRateThrottle
from .models import SupportTicket


def authenticated(request):
    try:
        user=owner(request.user);key=request.session.session_key
        if not key:return False
        stored=import_module(settings.SESSION_ENGINE).SessionStore(session_key=key).load()
        return str(stored.get(SESSION_KEY,''))==str(user.pk) and constant_time_compare(stored.get(HASH_SESSION_KEY,''),user.get_session_auth_hash())
    except (PermissionError,ValueError,TypeError,AttributeError):return False


@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def workspace(request):
    authorize=lambda:authenticated(request)
    try:
        if not authorize():return HttpResponseForbidden('Campus AI access unavailable.')
        if request.method=='GET':
            if request.GET.get('status')=='reviewed_knowledge':
                from cwic.academic_distribution_r301 import delivery as knowledge_delivery,partition_response,delivery_options
                options=delivery_options(request.GET)
                bundle=knowledge_delivery(request.user,authorize,known=options.pop('known'))
                response=JsonResponse(partition_response(bundle,**options));response['Cache-Control']='private, no-store';return response
            if request.GET.get('status')=='recall':
                from .revision_web_r146 import revision_policy,current_courses
                u,policy=revision_policy(request.user,'recall');courses=current_courses(u)
                latest,again=revision_policy(request.user,'recall')
                if not authorize() or latest.pk!=u.pk or str(latest.browser_security_epoch)!=str(u.browser_security_epoch) or again!=policy or current_courses(latest)!=courses or not policy['preview_allowed']:return HttpResponseForbidden('Recall access changed.')
                response=JsonResponse({'account':str(u.pk),'epoch':str(u.browser_security_epoch),'scope':salted_hmac('cw.browser.revision.r146',str(u.pk),algorithm='sha256').hexdigest(),'history_days':policy['history_days'],'course_ids':[c['id'] for c in courses]});response['Cache-Control']='no-store';return response
            if request.GET.get('status')=='notes':
                from .academic_workspace_r141 import fresh_user,list_records,own_snapshot
                u=fresh_user(request.user,'smart_notes');fresh_user(u,'study');fresh_user(u,'courses')
                cid=request.GET.get('course')
                if cid is not None:
                    if not 1<=len(cid)<=100:raise ValueError('Invalid course')
                    row=own_snapshot(u,'course',cid);courses=[row] if row and not row.get('deleted') else [];cursor=None
                else:
                    page=list_records(u,'course',after=int(request.GET.get('after','0')),limit=40);courses=page['records'];cursor=page['next']
                if not authorize():return HttpResponseForbidden('Account changed.')
                current=fresh_user(request.user,'smart_notes');fresh_user(current,'study');fresh_user(current,'courses')
                if current.pk!=u.pk or str(current.browser_security_epoch)!=str(u.browser_security_epoch):return HttpResponseForbidden('Account changed.')
                return JsonResponse({'account':str(u.pk),'epoch':str(u.browser_security_epoch),'scope':salted_hmac('cw.browser.notes.r143',str(u.pk),algorithm='sha256').hexdigest(),'next':cursor,'courses':[{'id':r['id'],'revision':r['revision'],'digest':r['digest'],'name':(str(r['payload'].get('code',''))+' · '+str(r['payload'].get('title','')))[:240]} for r in courses if not r.get('review_required')]})
            info=status(request.user)
            if request.GET.get('status')=='1':return JsonResponse(info)
            eligible,ready=info['generation_eligible'],info['generation_ready']
            return _render(request,screen='chat_r161',chat_info=info,chat_generation_ready=ready,chat_generation_eligible=eligible)
        if not constant_time_compare(request.headers.get('X-CW-Account-Marker',''),_form_marker(request)):return HttpResponseForbidden('Account changed. Reopen.')
        if request.content_type!='application/json' or int(request.META.get('CONTENT_LENGTH') or '0')>MAX_REQUEST:raise ValueError('Invalid body')
        data=decode_request(request)
        if data.get('action')=='report':
            message=data.get('message')
            if set(data)!={'action','message','consent'} or data['consent'] is not True or not isinstance(message,str) or not 10<=len(message.strip())<=1500:raise ValueError('Review and consent to a bounded report.')
            if not SupportRateThrottle().allow_request(request,None):return JsonResponse({'detail':'Report allowance exhausted.'},status=429)
            if not authorize():return HttpResponseForbidden('Account changed.')
            SupportTicket.objects.create(user=request.user,category='ai_response',message=message.strip())
            return JsonResponse({'reported':True})
        from cwic.ai_quota_rules_m25b import require_request_id
        request_id=require_request_id(request.headers.get('Idempotency-Key'))
        if data.get('action')=='cancel_inference':
            if set(data)!={'action'}:raise ValueError('Invalid cancellation')
            from cwic.capacity_m27b import cancel_student_ticket
            return JsonResponse({'status':cancel_student_ticket(str(request.user.pk),request_id)})
        if data.get('action')=='confirm_action':
            from cwic.academic_actions_m36b import execute
            from .academic_workspace_r141 import Conflict
            try:return JsonResponse(execute(request.user,data,authorize,_form_marker(request)))
            except Conflict:return JsonResponse({'detail':'Record changed or confirmation expired; review again.'},status=409)
        from cwic.chat_delivery_m43b import delivery
        publish=delivery_authorizer(request.user,authorize)
        result=turn(request.user,data,authorize,lambda:generation_permitted(request),request_id=request_id,action_scope=_form_marker(request),publication=publish)
        authorize=lambda:result_delivery_authorized(result,publish,lambda origin:generation_permitted(request,origin))
        return delivery(request,result,authorize,JsonResponse)
    except InferenceQueueError as exc:
        response=JsonResponse({'detail':exc.public_detail,'code':exc.code},status=503);response['Retry-After']=str(exc.retry);return response
    except (ChatLimit,CoreQuotaExceeded,QuotaDenied) as exc:return JsonResponse({'detail':str(exc),'code':'core_or_compute_quota_exhausted'},status=429)
    except GenerationQuotaExceeded as exc:
        response=JsonResponse({'detail':str(exc),'code':'generation_quota_exhausted'},status=429);response['Retry-After']=str(exc.retry);return response
    except QuotaReplay as exc:return JsonResponse({'detail':str(exc),'code':exc.code},status=409)
    except QuotaStateError:return JsonResponse({'detail':'AI quota state requires review.'},status=503)
    except AdmissionDenied:return JsonResponse({'detail':'Campus AI inference is temporarily unavailable. Please retry shortly.'},status=503)
    except (PermissionError,PermissionDenied):return HttpResponseForbidden('Campus AI access changed.')
    except (ValueError,TypeError,OverflowError):return JsonResponse({'detail':'Check the selected question, consent and current access.'},status=400)
    except (OSError,RuntimeError,http.client.HTTPException,DatabaseError,APIException):return JsonResponse({'detail':'Campus AI unavailable. Use the local academic tools.'},status=503)
