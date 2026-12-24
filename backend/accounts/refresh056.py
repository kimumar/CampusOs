"""Rotate tracked compatibility sessions; never exchange a trusted credential."""
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.views import TokenRefreshView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.response import Response
from .auth_throttles import RefreshIPThrottle, RefreshCredentialThrottle
from .legacy_sessions_r57 import rotate, revoke


class VerifiedRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        return rotate(attrs['refresh'])


class VerifiedRefreshView(TokenRefreshView):
    serializer_class = VerifiedRefreshSerializer
    throttle_classes = (RefreshIPThrottle, RefreshCredentialThrottle)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([RefreshIPThrottle, RefreshCredentialThrottle])
def legacy_logout(request):
    raw = request.data.get('refresh') if hasattr(request.data,'get') else None
    if not isinstance(raw, str) or not 1 <= len(raw) <= 8192:
        raise AuthenticationFailed('Session unavailable')
    try:
        return Response(revoke(raw))
    except TokenError:
        raise AuthenticationFailed('Session unavailable')
