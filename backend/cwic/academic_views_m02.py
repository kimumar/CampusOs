"""Authenticated M02 API; uses existing Trust/DRF authentication and access policy."""
from zoneinfo import ZoneInfo
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from accounts.remote_enforcement_m11_r36 import fresh_content_state
from .academic_m02 import preview


def _private(data, status=200):
    response = Response(data, status=status)
    response['Cache-Control'] = 'private, no-store'
    return response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def exam_rescue_preview(request):
    # Refresh authorization rather than rely on cached client entitlement.
    user = request.user.__class__.objects.filter(pk=request.user.pk).first()
    if not user or fresh_content_state(user, 'exam_rescue') is None:
        return _private({'detail': 'Academic access is unavailable.'}, status=403)
    from accounts.assessment_guard_r147 import active
    if active(user,protected_only=True):return _private({'detail':'Study assistance unavailable during protected competition.'},403)
    try:
        result = preview(request.data, today=timezone.localdate(timezone=ZoneInfo('Africa/Lagos')))
    except (ValueError, TypeError, KeyError, OverflowError):
        return _private({'detail': 'Check topic titles, examination dates, estimated minutes and available study time.'}, status=400)
    if active(user,protected_only=True):return _private({'detail':'Study assistance unavailable during protected competition.'},403)
    # An infeasible plan does not consume a free planning allowance.
    if not result['scheduled_minutes']:
        if fresh_content_state(user, 'exam_rescue') is None:return _private({'detail':'Academic access changed.'},403)
        return _private(result)
    from accounts.academic_quota_m24 import consume, QuotaExceeded
    try: result['quota']=consume(user,'catch_up' if request.data.get('catch_up') is True else 'exam_rescue',request.data,required_feature='exam_rescue')
    except QuotaExceeded as e:return _private({'detail':str(e),'code':'free_quota_exhausted'},429)
    except PermissionError:return _private({'detail':'Academic access unavailable.'},403)
    if active(user,protected_only=True):return _private({'detail':'Study assistance unavailable during protected competition.'},403)
    if fresh_content_state(user, 'exam_rescue',paid=not result['quota']['limited']) is None:return _private({'detail':'Academic access changed.'},403)
    return _private(result)
