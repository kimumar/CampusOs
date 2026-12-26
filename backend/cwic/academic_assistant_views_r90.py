"""No academic records are fetched or stored by this opt-in generation route."""
import http.client
from .adaptive_compute_rules_m35a import InferenceQueueError
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied, APIException, ParseError
from rest_framework_simplejwt.exceptions import TokenError
from .academic_generation_r90 import generate, model_enabled, validate_request
from .model_admission_r96 import admission
from .inference_gateway_r136 import scope, AdmissionDenied
from .inference_budget_r158 import capacity,QuotaDenied
from .ai_quota_m25b import CoreQuotaExceeded,GenerationQuotaExceeded,QuotaReplay,QuotaStateError
from .semantic_safety_r131 import SafetyRejected
from .model_circuit_r127 import model_attempt
from .feature_gateway_r158 import generation_owner,generation_features
from .model_policy_r99 import configured_policy, verify_installed
from django.db import DatabaseError
from django.utils import timezone
from .generation_request_r129 import decode_request, MAX_REQUEST


class GenerationJSONParser(JSONParser):
    def parse(self, stream, media_type=None, parser_context=None):
        try:return decode_request(stream)
        except (ValueError,TypeError,OverflowError) as exc:raise ParseError('Invalid or oversized generation request') from exc


def private(data, status=200):
    response = Response(data, status=status)
    response['Cache-Control'] = 'private, no-store'
    return response


def permitted(request,origin='assistant'):
    user=generation_owner(request.user,origin)
    if user is None:return False
    # Do not repeat a one-use request proof; revalidate the same authenticated
    # token's account/session/device and its expiry, without issuing a new token.
    authenticator=request.successful_authenticator
    token=request.auth
    if not hasattr(authenticator,'get_user') or not hasattr(token,'check_exp'):
        return False
    try:
        token.check_exp(current_time=timezone.now())
        if authenticator.get_user(token).pk!=user.pk:return False
        from accounts.remote_enforcement_m11_r36 import enforce
        enforce(request,user)
        from django.conf import settings
        if getattr(settings,'CW_INTEGRITY_REQUIRED',False):
            from .models import TrustIntegrity
            from .integrity055d import verdict_current
            verdict=TrustIntegrity.objects.filter(session_id=token.get('cw_sid'),expires_at__gt=timezone.now()).first()
            if not verdict_current(verdict,token.get('cw_device')):return False
    except (AuthenticationFailed,PermissionDenied,TokenError,ValueError,TypeError):return False
    return True


def readiness(authorize):
    if not authorize():return False,False
    policy=configured_policy()
    if policy is None:return authorize(),False
    try:
        measured=capacity(policy)
        verify_installed(policy)
        entitled=authorize()
        return entitled,entitled and configured_policy()==policy and capacity(policy)==measured
    except (ValueError,TypeError,OSError,RuntimeError,http.client.HTTPException):return authorize(),False


def run_paid(account,authorize,data,*,origin='assistant',request_id=None,reuse_receipt=None,allow_reuse=True):
    """Shared generation gateway with one account quota and one global lane.
    Only a validated, explicitly consented excerpt reaches the local model.
    """
    generation_features(origin)
    if origin=='free_promo':raise PermissionDenied('Free Campus AI is Logical-only.')
    if not authorize():raise PermissionDenied('Academic access changed.')
    policy=configured_policy()
    if policy is None:raise ValueError('Model unavailable')
    general=data.get('excerpt')==''
    if general:
        from .tutor_rules_r181 import general_request
        question,mode=general_request(data,plus=origin!='free_promo');excerpt=''
        if mode=='visual' and policy.get('visual_drawings_enabled') is not True:raise ValueError('Generated visual assistance is disabled')
    else:excerpt,question,mode=validate_request(data)
    if origin!='chat':
        from .academic_feature_r162 import feature_request
        feature_request(origin,data)
    from .ai_quota_rules_m25b import require_request_id
    request_id=require_request_id(request_id)
    lane='free_promo' if origin=='free_promo' else 'paid_academic'
    context=None; witness=None; progression=None
    if lane=='paid_academic':
        from .course_context_r183 import load_context
        context,witness=load_context(account,question,plus=True)
        if general:
            from .adaptive_progress_r187 import request_context
            progression=request_context(data,plus=True)
    from .academic_generation_r90 import preflight_context
    stage_plan=preflight_context(policy,question,mode,excerpt,plus=lane=='paid_academic',course_context=context,practice_history=progression)
    deletion_revision=None
    def phase_check():
        if not authorize():raise PermissionDenied('Academic access changed.')
        if configured_policy()!=policy:raise ValueError('Model policy changed')
        if lane=='paid_academic' and load_context(account,question,plus=True)!=(context,witness):
            raise PermissionDenied('Course context changed.')
        if deletion_revision is not None and private_deletion_revision(account)!=deletion_revision:
            raise PermissionDenied('Private academic data changed.')
    def phase_authorized():
        phase_check();return True
    from .reuse_rules_m35b import eligible_request
    reusable=allow_reuse and lane=='paid_academic' and eligible_request(data,context,witness,progression)
    if reusable:
        from .ai_quota_m25b import private_deletion_revision
        deletion_revision=private_deletion_revision(account)
    if reuse_receipt is not None:
        if not reusable:raise QuotaReplay('This saved study response is no longer current.','study_reuse_expired')
        from .ai_quota_m25b import reuse_core
        phase_check()
        receipt=reuse_core(account,lane,request_id,data,origin=origin,policy=policy,token=reuse_receipt,check=phase_check,context=context,witness=witness,privacy_revision=deletion_revision)
        phase_check()
        return {'reuse_approved':True,'reuse_receipt':receipt}
    with admission(lane, authorize=authorize, account=str(account), request_id=request_id) as fence:
        phase_check()
        # Verify the pinned local model before committing any student quota.
        # The in-scope checks below repeat this after reservation to detect drift.
        verify_installed(policy)
        phase_check()
        # Scope atomically reserves account quota, short-window fair use and
        # the lane's share of the measured global compute budget.
        with scope(lane,policy['model'],fence=fence,authorize=phase_authorized,maximum=3,
                   policy=policy,account=str(account),request_id=request_id,request_payload=data,stage_plan=stage_plan):
            with model_attempt():
                verify_installed(policy)
                try:
                    if general:
                        from .academic_generation_r90 import generate_general
                        result=generate_general(policy['model'],question,mode,plus=lane=='paid_academic',course_context=context,practice_history=progression,check=phase_check)
                    else:result=generate(policy['model'],excerpt,question,mode,plus=lane=='paid_academic',check=phase_check)
                except SafetyRejected:return None
                if general and result is not None and 'drawing' in result and policy.get('visual_drawings_enabled') is not True:
                    raise ValueError('Generated visual assistance is disabled')
                if lane=='free_promo' and not general:
                    from .tier_rules_r180 import restrict_free_grounded
                    result=restrict_free_grounded(result,mode)
                verify_installed(policy)
        phase_check()
    phase_check()
    if reusable and result is not None:
        from .ai_quota_m25b import issue_reuse_receipt
        receipt=issue_reuse_receipt(account,lane,request_id,data,origin=origin,policy=policy,result=result,check=phase_check,context=context,witness=witness,privacy_revision=deletion_revision)
        if receipt is not None:result={**result,'reuse_receipt':receipt}
    phase_check()
    return result


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
@parser_classes([GenerationJSONParser])
def academic_generation(request):
    # CW_ACADEMIC_LOCAL_AI_R90 alone can no longer activate inference.
    try:
        from .academic_feature_r162 import public_origin, feature_request, feature_access, sample
        try:origin=public_origin(request.query_params.get('origin','assistant'))
        except ValueError:return private({'detail':'Unknown academic feature.'},400)
        authorize=lambda:permitted(request,origin) if origin!='assistant' else permitted(request)
        if request.method=='GET':
            entitled,ready=readiness(authorize)
            if origin=='free_promo' and entitled:
                from .ai_quota_m25b import free_promo_capacity_ready
                ready=ready and free_promo_capacity_ready()
            preview=origin!='assistant' and feature_access(request.user,origin)
            if preview:
                from accounts.conversion_analytics_r174 import record_preview
                try:record_preview(request.user,origin)
                except (ValueError,DatabaseError):pass
            entitled=authorize()
            preview=preview and feature_access(request.user,origin)
            return private({'eligible':entitled,'enabled':entitled and ready,**({'sample':sample(origin)} if preview else {})})
        if not authorize():return private({'detail':'Eligible academic access is required.'},403)
        try:
            if int(request.META.get('CONTENT_LENGTH') or '0')>MAX_REQUEST:return private({'detail':'Request too large.'},413)
            from .reuse_rules_m35b import split_receipt
            data,reuse_receipt=split_receipt(request.data)
            feature_request(origin,data)
            from .ai_quota_rules_m25b import require_request_id
            request_id=require_request_id(request.headers.get('Idempotency-Key'))
        except (ValueError,TypeError,ParseError):return private({'detail':'Check excerpt, question, explicit consent and Idempotency-Key.'},400)
        result=run_paid(request.user.pk,authorize,data,origin=origin,request_id=request_id,reuse_receipt=reuse_receipt)
        if result is None:return private({'detail':'This material is not eligible for optional generation. Use local study tools.'},400)
        if not authorize():return private({'detail':'Academic access changed.'},403)
        return private(result)
    except AdmissionDenied as exc:
        return private({'detail':str(exc)},403)
    except InferenceQueueError as exc:
        response=private({'detail':exc.public_detail,'code':exc.code},503);response['Retry-After']=str(exc.retry);return response
    except CoreQuotaExceeded as exc:
        return private({'detail':str(exc),'code':'core_quota_exhausted'},429)
    except GenerationQuotaExceeded as exc:
        response=private({'detail':str(exc),'code':'generation_quota_exhausted'},429);response['Retry-After']=str(exc.retry);return response
    except QuotaReplay as exc:
        return private({'detail':str(exc),'code':exc.code},409)
    except QuotaStateError:
        return private({'detail':'AI quota state requires review.'},503)
    except QuotaDenied as exc:
        response=private({'detail':str(exc)},429);response['Retry-After']=str(exc.retry);return response
    except SafetyRejected as exc:
        return private({'detail':str(exc)},400)
    except (PermissionDenied, PermissionError) as exc:
        return private({'detail':str(exc)},403)
    except Exception as exc:
        import traceback; traceback.print_exc()
        if isinstance(exc, (ValueError,TypeError,OSError,RuntimeError,http.client.HTTPException,DatabaseError,APIException)):
            return private({'detail':'Generation unavailable. Use the local academic coach or retry later.'},503)
        raise
