"""Recover a lost device using password, verified email and fresh device proof.
Not a password reset; the account and trial history are never replaced.
"""
import hmac,secrets
from datetime import timedelta
from django.conf import settings
from django.contrib.auth import authenticate,get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view,permission_classes,authentication_classes,throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from accounts.auth_throttles import RecoveryIPThrottle,RecoveryAccountThrottle,reserve_password_attempt,password_verified
from accounts.brevo_mail import send_message
from .models import DeviceRecovery,TrustedDevice,TrustedSession,DomainEvent
from .trust052 import consume,start_session,invalid,enabled,token_response
from accounts.legacy_sessions_r57 import marker as account_marker
from .trust_primitives052 import token_digest
from .trust_rules055d import recovery_digest

def credentials(request):
    provider=request.data.get('provider')
    if provider is not None:
        import jwt
        from .oidc052 import verify_identity
        from .models import ExternalIdentity
        try:
            claims=verify_identity(provider,request.data.get('identity_token'),request.data.get('nonce'))
            identity=ExternalIdentity.objects.select_related('user').get(provider=provider,subject=claims['sub'])
            user=identity.user
            if not user.is_active or not user.email_verified or user.is_staff or user.is_superuser:raise ValueError()
            request._cw_recovery_identity=(provider,claims['sub'])
            return user
        except (jwt.PyJWTError,ExternalIdentity.DoesNotExist,KeyError,TypeError,OSError):raise ValueError('Provider verification failed')
    email,password=request.data.get('email'),request.data.get('password')
    from accounts.auth_input_r106 import email_value,password_value
    email=email_value(email)
    if not email or not password_value(password):raise ValueError()
    reserve_password_attempt(request)
    user=authenticate(request,email=email,password=password)
    if user:password_verified(request)
    if not user or not user.email_verified or user.is_staff or user.is_superuser:raise ValueError()
    return user

@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([RecoveryIPThrottle,RecoveryAccountThrottle])
def request_recovery(request):
    if not enabled():return Response(status=404)
    try:
        proof_binding=token_digest(request.data.get('identity_token')) if request.data.get('provider') is not None else ''
        key,_=consume(request.data,'rec_start',proof_binding);user=credentials(request)
        now=timezone.now();code=secrets.token_urlsafe(18)
        with transaction.atomic():
            marker=account_marker(user)
            user=get_user_model().objects.select_for_update().get(pk=user.pk)
            if not hmac.compare_digest(marker,account_marker(user)) or not user.is_active or not user.email_verified:return invalid()
            if request.data.get('provider') is not None and not user.externalidentity_set.filter(provider=request._cw_recovery_identity[0],subject=request._cw_recovery_identity[1]).exists():return invalid()
            existing=DeviceRecovery.objects.filter(user=user).first()
            if existing and existing.issued_at>now-timedelta(minutes=2):return Response({'detail':'Wait before requesting another code.'},status=429)
            DeviceRecovery.objects.update_or_create(user=user,defaults={'key_id':key,'digest':recovery_digest(settings.SECRET_KEY,user.pk,key,code),'password_marker':account_marker(user),'expires_at':now+timedelta(minutes=10),'issued_at':now,'attempts':0})
        try:send_message(user.email,'Campus Walk device recovery',f'Your one-time recovery code is {code}. It expires in 10 minutes. Completing recovery revokes every previous device and session. Do not share this code.')
        except Exception:return Response({'detail':'Recovery email could not be sent. Try again later.'},status=503)
        return Response({'detail':'Check your verified email for your recovery code.'})
    except (ValueError,TypeError,AttributeError):return invalid()

@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([RecoveryIPThrottle,RecoveryAccountThrottle])
def finish_recovery(request):
    if not enabled():return Response(status=404)
    try:
        code=request.data.get('code');proof_binding=token_digest(code)
        if request.data.get('provider') is not None:proof_binding+=token_digest(request.data.get('identity_token'))
        key,public=consume(request.data,'rec_finish',proof_binding);user=credentials(request)
        with transaction.atomic():
            marker=account_marker(user)
            user=get_user_model().objects.select_for_update().get(pk=user.pk)
            if not hmac.compare_digest(marker,account_marker(user)) or not user.is_active or not user.email_verified:return invalid()
            if request.data.get('provider') is not None and not user.externalidentity_set.filter(provider=request._cw_recovery_identity[0],subject=request._cw_recovery_identity[1]).exists():return invalid()
            row=DeviceRecovery.objects.select_for_update().filter(user=user).first();now=timezone.now()
            if not row or row.key_id!=key or row.expires_at<=now or row.attempts>=5 or not hmac.compare_digest(row.password_marker,account_marker(user)):return invalid()
            row.attempts+=1;row.save(update_fields=['attempts'])
            if not hmac.compare_digest(row.digest,recovery_digest(settings.SECRET_KEY,user.pk,key,code)):return invalid()
            # A revoked key cannot be re-enrolled. Never silently undo revocation.
            if TrustedDevice.objects.filter(user=user,key_id=key,revoked_at__isnull=False).exists():return Response({'detail':'Use a new device key. This key was previously revoked.'},status=409)
            TrustedSession.objects.filter(user=user,revoked_at__isnull=True).update(revoked_at=now)
            TrustedDevice.objects.filter(user=user,revoked_at__isnull=True).exclude(key_id=key).update(revoked_at=now)
            row.delete()
            from .restore_r109 import revoke_restore
            revoke_restore(user)
            from .account_trust055e import bump_entitlement
            bump_entitlement(user)
            result=start_session(user,key,public,'Recovered device')
            DomainEvent.objects.create(key='trust:recovery:'+secrets.token_hex(16),kind='trust.device_recovery',payload={'account':str(user.pk)})
            return token_response(result)
    except (ValueError,TypeError,AttributeError):return invalid()
