"""Authenticated, ephemeral image input for mobile and same-origin browser."""
import http.client
from .adaptive_compute_rules_m35a import InferenceQueueError
from django.db import DatabaseError
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from django.utils.crypto import constant_time_compare
from rest_framework.decorators import api_view,permission_classes,parser_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import JSONParser
from rest_framework.exceptions import APIException,ParseError,PermissionDenied
from .vision_rules_r187 import MAX_BODY
from .vision_generation_r187 import run_image,accepted_vision
from .model_policy_r99 import configured_policy
from .generation_request_r129 import decode_request
from .academic_assistant_views_r90 import permitted,private
from .chat_api_r161 import authenticated
from .ai_quota_m25b import GenerationQuotaExceeded,QuotaReplay,QuotaStateError
from .inference_budget_r158 import QuotaDenied
from .inference_gateway_r136 import AdmissionDenied
from accounts.student_web_r133 import student_route,_form_marker

NOTICE='Image understanding is not accepted. Use existing OCR or describe your image.'
class ImageParser(JSONParser):
    def parse(self,stream,media_type=None,parser_context=None):
        try:return decode_request(stream,MAX_BODY)
        except (ValueError,TypeError,OverflowError):raise ParseError('Invalid bounded image request') from None


def perform(method,actor,authorize,data,key,respond):
    try:
        if not authorize():return respond({'detail':'Current Plus and academic access required.'},403)
        if method=='GET':
            enabled=accepted_vision(configured_policy())
            if not authorize():return respond({'detail':'Academic access changed.'},403)
            return respond({'eligible':True,'enabled':enabled,'notice':'Unverified educational image interpretation; review original labels.' if enabled else NOTICE},200)
        # Fail closed before parsing or allocating image buffers while disabled.
        if not accepted_vision(configured_policy()):return respond({'detail':NOTICE},503)
        result=run_image(actor,data(),authorize,key)
        if not authorize():return respond({'detail':'Academic access changed.'},403)
        return respond(result,200)
    except InferenceQueueError as exc:return respond({'detail':exc.public_detail,'code':exc.code},503)
    except (PermissionError,PermissionDenied):return respond({'detail':'Academic access changed.'},403)
    except (GenerationQuotaExceeded,QuotaDenied):return respond({'detail':'Generation allowance or compute exhausted.'},429)
    except QuotaReplay:return respond({'detail':'Request already used.'},409)
    except (AdmissionDenied,QuotaStateError,OSError,RuntimeError,http.client.HTTPException,DatabaseError):return respond({'detail':'Image understanding unavailable. Use OCR or manual description.'},503)
    except (ValueError,TypeError,OverflowError,ParseError):return respond({'detail':'Check consent, image format and size.'},400)
    except APIException:return respond({'detail':'Image request unavailable.'},503)

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
@parser_classes([ImageParser])
def image_input(request):
    return perform(request.method,request.user,lambda:authenticated(request) and permitted(request,'chat'),lambda:request.data,request.headers.get('Idempotency-Key'),private)

@student_route
@csrf_protect
@require_http_methods(['GET','POST'])
def browser_input(request):
    from accounts.generation_web_r158 import permitted as browser_permitted
    from accounts.chat_web_r161 import authenticated as browser_authenticated
    def respond(data,status):
        r=JsonResponse(data,status=status);r['Cache-Control']='private, no-store';return r
    def authorize():return browser_authenticated(request) and browser_permitted(request,'chat') and (request.method=='GET' or constant_time_compare(request.headers.get('X-CW-Account-Marker',''),_form_marker(request)))
    def body():
        if request.content_type!='application/json' or int(request.META.get('CONTENT_LENGTH') or '0')>MAX_BODY:raise ValueError('Image input too large')
        return decode_request(request,MAX_BODY)
    return perform(request.method,request.user,authorize,body,request.headers.get('Idempotency-Key'),respond)
