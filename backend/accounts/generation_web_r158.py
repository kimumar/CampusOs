"""Same-origin opt-in academic generation through the shared paid gateway.
No session history, upload, automatic note transfer or alternate model/quota.
"""
import http.client
from importlib import import_module
from django.conf import settings
from django.contrib.auth import SESSION_KEY,HASH_SESSION_KEY
from django.http import HttpResponseForbidden,JsonResponse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from django.utils.crypto import constant_time_compare
from django.db import DatabaseError
from rest_framework.exceptions import APIException,PermissionDenied
from cwic.academic_assistant_views_r90 import readiness,run_paid
from cwic.feature_gateway_r158 import generation_owner
from cwic.generation_request_r129 import decode_request,MAX_REQUEST
from cwic.academic_generation_r90 import validate_request
from cwic.inference_budget_r158 import QuotaDenied
from cwic.ai_quota_m25b import CoreQuotaExceeded,GenerationQuotaExceeded,QuotaReplay,QuotaStateError
from .student_web_r133 import student_route,_render,_form_marker


def permitted(request,origin='assistant'):
    # Re-read the actual backing session and current security hash on every
    # inference phase, not merely the user object cached by middleware.
    try:
        user=generation_owner(request.user,origin)
        if user is None or user.is_staff or user.is_superuser:return False
        key=request.session.session_key
        if not key:return False
        store=import_module(settings.SESSION_ENGINE).SessionStore(session_key=key)
        session=store.load()
        return str(session.get(SESSION_KEY,''))==str(user.pk) and constant_time_compare(session.get(HASH_SESSION_KEY,''),user.get_session_auth_hash())
    except (PermissionError,ValueError,TypeError,AttributeError):return False


@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def workspace(request):
    try:
        from cwic.academic_feature_r162 import public_origin,feature_request,labels,sample,feature_access
        try:origin=public_origin(request.GET.get('origin','assistant'))
        except ValueError:return HttpResponseForbidden('Unknown academic feature.')
        authorize=lambda:permitted(request,origin) if origin!='assistant' else permitted(request)
        if not feature_access(request.user,origin):return HttpResponseForbidden('Academic feature unavailable.')
        if request.method=='GET':
            entitled,ready=readiness(authorize)
            if origin=='free_promo' and entitled:
                from cwic.ai_quota_m25b import free_promo_capacity_ready
                ready=ready and free_promo_capacity_ready()
            if request.GET.get('status')=='1':return JsonResponse({'eligible':entitled,'enabled':ready,'sample':sample(origin)})
            return _render(request,screen='generation_r158',generation_eligible=entitled,generation_ready=ready,generation_origin=origin,generation_label=labels[origin],generation_sample=sample(origin),generation_practice_only=origin in {'mock','recall'})
        if not authorize():return HttpResponseForbidden('Academic generation unavailable.')
        if not constant_time_compare(request.headers.get('X-CW-Account-Marker',''),_form_marker(request)):
            return HttpResponseForbidden('Account changed. Reopen the workspace.')
        try:
            if request.content_type!='application/json' or int(request.META.get('CONTENT_LENGTH') or '0')>MAX_REQUEST:raise ValueError('Invalid body')
            from cwic.reuse_rules_m35b import split_receipt
            data,reuse_receipt=split_receipt(decode_request(request));feature_request(origin,data)
            from cwic.ai_quota_rules_m25b import require_request_id
            request_id=require_request_id(request.headers.get('Idempotency-Key'))
        except (ValueError,TypeError,OverflowError):return JsonResponse({'detail':'Check excerpt, question, explicit consent and Idempotency-Key.'},status=400)
        result=run_paid(request.user.pk,authorize,data,origin=origin,request_id=request_id,reuse_receipt=reuse_receipt)
        if result is None:return JsonResponse({'detail':'This material is not eligible for optional generation. Use local study tools.'},status=400)
        if not authorize():return HttpResponseForbidden('Academic access changed.')
        return JsonResponse(result)
    except CoreQuotaExceeded as exc:return JsonResponse({'detail':str(exc),'code':'core_quota_exhausted'},status=429)
    except QuotaDenied as exc:
        response=JsonResponse({'detail':str(exc)},status=429);response['Retry-After']=str(exc.retry);return response
    except GenerationQuotaExceeded as exc:
        response=JsonResponse({'detail':str(exc),'code':'generation_quota_exhausted'},status=429);response['Retry-After']=str(exc.retry);return response
    except QuotaReplay as exc:return JsonResponse({'detail':str(exc),'code':exc.code},status=409)
    except QuotaStateError:return JsonResponse({'detail':'AI quota state requires review.'},status=503)
    except (PermissionDenied,PermissionError):return HttpResponseForbidden('Academic access changed.')
    except (ValueError,TypeError,OSError,RuntimeError,http.client.HTTPException,DatabaseError,APIException):
        return JsonResponse({'detail':'Generation unavailable. Use the local academic tools or retry later.'},status=503)
