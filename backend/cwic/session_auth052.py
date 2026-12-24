import hmac
from django.conf import settings
from django.utils import timezone
from django.core.exceptions import ValidationError
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from .models import TrustedSession
from accounts.authentication056 import check_account
from accounts.legacy_sessions_r57 import marker as account_marker
from .trust_primitives052 import token_digest

class SessionAuthentication(JWTAuthentication):
    def authenticate(self,request):
        result=super().authenticate(request)
        if result and getattr(settings,"CW_REQUEST_PROOF_REQUIRED",False):
            user,token=result
            sid=token.get("cw_sid")
            if not sid:raise AuthenticationFailed("Trusted device proof required")
            session=TrustedSession.objects.select_related("device").filter(pk=sid,user=user,device__user=user,device__key_id=token.get("cw_device"),revoked_at__isnull=True,device__revoked_at__isnull=True,expires_at__gt=timezone.now()).first()
            if not session or not hmac.compare_digest(session.password_marker,account_marker(user)):raise AuthenticationFailed("Session no longer authorized")
            from .request_proof054 import enforce
            enforce(request,session)
        if result and getattr(settings,'CW_INTEGRITY_REQUIRED',False):
            from .models import TrustIntegrity
            _,token=result
            allowed={'/api/v1/auth/trust/integrity/challenge/','/api/v1/auth/trust/integrity/verify/','/api/v1/auth/trust/logout/'}
            if request.path not in allowed:
                verdict=TrustIntegrity.objects.filter(session_id=token.get('cw_sid'),expires_at__gt=timezone.now()).first()
                from .integrity055d import verdict_current
                if not verdict_current(verdict,token.get('cw_device')):raise AuthenticationFailed('Application/device integrity verification required')
        if result:
            from accounts.remote_enforcement_m11_r36 import enforce
            enforce(request,result[0])
        return result

    def get_user(self,validated_token):
        user=check_account(super().get_user(validated_token))
        if getattr(settings,'CW_OWNER_MFA_REQUIRED',False) and (user.is_staff or user.is_superuser):raise AuthenticationFailed('Use owner browser MFA')
        sid=validated_token.get('cw_sid')
        if sid and validated_token.get('cw_legacy_sid'):
            raise AuthenticationFailed('Conflicting session credentials')
        if not sid:
            if settings.CW_TRUST_REQUIRED or validated_token.get("cw_device"): raise AuthenticationFailed('Trusted device login required')
            from accounts.legacy_sessions_r57 import session_for
            session_for(user, validated_token)
            return user
        try:
            s=TrustedSession.objects.select_related('device').get(pk=sid,user=user,revoked_at__isnull=True,expires_at__gt=timezone.now(),device__revoked_at__isnull=True,device__user=user)
        except (TrustedSession.DoesNotExist,ValueError,TypeError,ValidationError):raise AuthenticationFailed('Session revoked or expired')
        if not user.email_verified or not hmac.compare_digest(s.password_marker,account_marker(user)) or validated_token.get('cw_device')!=s.device.key_id:raise AuthenticationFailed('Session no longer authorized')
        return user

