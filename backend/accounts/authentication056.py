"""Verified legacy credentials, independent of optional CWIC migrations."""
from django.conf import settings
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication


def check_account(user):
    if not user or not user.is_active or not user.email_verified:
        raise AuthenticationFailed('Account verification required')
    if getattr(settings, 'CW_OWNER_MFA_REQUIRED', False) and (user.is_staff or user.is_superuser):
        raise AuthenticationFailed('Use the owner browser portal')
    return user


class VerifiedJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        result=super().authenticate(request)
        if result:
            from .remote_enforcement_m11_r36 import enforce
            enforce(request,result[0])
        return result

    def get_user(self, validated_token):
        user = check_account(super().get_user(validated_token))
        if validated_token.get('cw_sid') or validated_token.get('cw_device') or getattr(settings, 'CW_TRUST_REQUIRED', False):
            raise AuthenticationFailed('Use trusted device authentication')
        from .legacy_sessions_r57 import session_for
        session_for(user, validated_token)
        return user

