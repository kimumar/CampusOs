from rest_framework.decorators import api_view, permission_classes, throttle_classes, parser_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from uuid import uuid4
from cwic.academic_assistant_views_r90 import GenerationJSONParser
from .support_rules_r180 import message as checked_message


class SupportRateThrottle(UserRateThrottle):
    scope = "support"


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([SupportRateThrottle])
@parser_classes([GenerationJSONParser])
def create_ticket(request):
    from . import support_chat_r180 as service
    def private(data,status):
        response=Response(data,status=status);response['Cache-Control']='private, no-store';return response
    data=request.data
    if type(data) is not dict or set(data)!={'category','message'}:return private({'detail':'Invalid support request.'},400)
    topics={'bug':'bug','payment':'billing','privacy':'privacy','general':'other','ai_response':'ai_availability'}
    category=data['category']
    if type(category) is not str or category not in topics:return private({'detail':'Choose a support category.'},400)
    try:
        body=checked_message(data['message'])
        result=service.start(request.user,topics[category],body,request.headers.get('Idempotency-Key') or str(uuid4()))
        return private({'id':result['id'],'message':'Support request received.'},201)
    except PermissionError:return private({'detail':'Support unavailable.'},403)
    except (ValueError,TypeError,OverflowError):return private({'detail':'Check the support request.'},400)
