"""Account-scoped protected-window admission for connected client-local study tools."""
from django.http import JsonResponse
from django.views.decorators.http import require_GET
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .student_web_r133 import student_route
from .assessment_guard_r147 import active


def state(user):
    return {'protected':active(user,protected_only=True)}


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_access(request):
    from .remote_enforcement_m11_r36 import fresh_content_state
    # Restriction state must remain available even if academic use is disabled.
    if fresh_content_state(request.user,'account',rights=True) is None:return Response(status=403)
    result=state(request.user)
    if fresh_content_state(request.user,'account',rights=True) is None:return Response(status=403)
    response=Response(result);response['Cache-Control']='private, no-store';return response


@student_route
@require_GET
def browser_access(request):
    response=JsonResponse(state(request.user));response['Cache-Control']='private, no-store';return response
