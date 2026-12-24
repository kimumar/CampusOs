"""Android chat shares the browser turn service and existing verified token checks."""
import http.client
from .adaptive_compute_rules_m35a import InferenceQueueError
from django.db import DatabaseError
from django.utils import timezone
from django.conf import settings
from rest_framework.decorators import api_view,permission_classes,parser_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import APIException,AuthenticationFailed,PermissionDenied
from rest_framework_simplejwt.exceptions import TokenError
from .academic_assistant_views_r90 import GenerationJSONParser,private,permitted as generation_permitted
from .chat_service_r161 import owner,status,turn,ChatLimit,delivery_authorizer,result_delivery_authorized
from .inference_budget_r158 import QuotaDenied
from .inference_gateway_r136 import AdmissionDenied
from .ai_quota_m25b import CoreQuotaExceeded,GenerationQuotaExceeded,QuotaReplay,QuotaStateError


def authenticated(request):
    try:
        user=owner(request.user);auth=request.successful_authenticator;token=request.auth
        if not hasattr(auth,'get_user') or not hasattr(token,'check_exp'):return False
        token.check_exp(current_time=timezone.now())
        if auth.get_user(token).pk!=user.pk:return False
        from accounts.remote_enforcement_m11_r36 import enforce
        enforce(request,user)
        if getattr(settings,'CW_INTEGRITY_REQUIRED',False):
            from .models import TrustIntegrity
            from .integrity055d import verdict_current
            if not verdict_current(TrustIntegrity.objects.filter(session_id=token.get('cw_sid'),expires_at__gt=timezone.now()).first(),token.get('cw_device')):return False
        return True
    except (AuthenticationFailed,PermissionDenied,TokenError,PermissionError,ValueError,TypeError):return False


@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
@parser_classes([GenerationJSONParser])
def chat(request):
    authorize=lambda:authenticated(request)
    try:
        if not authorize():return private({'detail':'Campus AI access unavailable.'},403)
        if request.method=='GET':
            if request.query_params.get('status')=='reviewed_knowledge':
                from .academic_distribution_r301 import delivery as knowledge_delivery,partition_response,delivery_options
                options=delivery_options(request.query_params)
                bundle=knowledge_delivery(request.user,authorize,request,known=options.pop('known'))
                return private(partition_response(bundle,**options))
            result=status(request.user)
            if not authorize():return private({'detail':'Campus AI access changed.'},403)
            return private(result)
        from .ai_quota_rules_m25b import require_request_id
        request_id=require_request_id(request.headers.get('Idempotency-Key'))
        if request.data.get('action')=='prepare_local':
            from accounts.offline_allowance_r99 import reserve_ai_core,GrantConflict
            try:return private(reserve_ai_core(request,request.data,request_id,authorize))
            except GrantConflict as exc:return private({'detail':str(exc)},409)
        if request.data.get('action')=='cancel_inference':
            if set(request.data)!={'action'}:raise ValueError('Invalid cancellation')
            from .capacity_m27b import cancel_student_ticket
            return private({'status':cancel_student_ticket(str(request.user.pk),request_id)})
        from .chat_delivery_m43b import delivery
        publish=delivery_authorizer(request.user,authorize)
        result=turn(request.user,request.data,authorize,lambda:generation_permitted(request),request_id=request_id,publication=publish)
        authorize=lambda:result_delivery_authorized(result,publish,lambda origin:generation_permitted(request,origin))
        return delivery(request,result,authorize,private)
    except InferenceQueueError as exc:
        response=private({'detail':exc.public_detail,'code':exc.code},503);response['Retry-After']=str(exc.retry);return response
    except (ChatLimit,CoreQuotaExceeded,QuotaDenied) as exc:return private({'detail':str(exc),'code':'core_or_compute_quota_exhausted'},429)
    except GenerationQuotaExceeded as exc:
        response=private({'detail':str(exc),'code':'generation_quota_exhausted'},429);response['Retry-After']=str(exc.retry);return response
    except QuotaReplay as exc:return private({'detail':str(exc),'code':exc.code},409)
    except QuotaStateError:return private({'detail':'AI quota state requires review.'},503)
    except AdmissionDenied:return private({'detail':'Campus AI inference is temporarily unavailable. Please retry shortly.'},503)
    except (PermissionError,PermissionDenied):return private({'detail':'Campus AI access changed.'},403)
    except (ValueError,TypeError,OverflowError):return private({'detail':'Check the selected question, consent and current access.'},400)
    except (OSError,RuntimeError,http.client.HTTPException,DatabaseError,APIException):return private({'detail':'Campus AI unavailable. Use the local academic tools.'},503)
