"""Opt-in API proof-of-possession. Each accepted nonce is retained for 3 minutes."""
from datetime import timedelta
import hmac
from django.contrib.auth import get_user_model
from accounts.authentication056 import check_account
from accounts.legacy_sessions_r57 import marker as account_marker
from django.utils import timezone
from django.db import transaction,IntegrityError
from rest_framework.exceptions import AuthenticationFailed
from .models import RequestReplay, TrustedSession
from .trust_primitives052 import request_bytes,verify_signature

def enforce(request,session):
    try:
        nonce=request.META.get('HTTP_X_CW_NONCE');stamp=request.META.get('HTTP_X_CW_TIMESTAMP');sig=request.META.get('HTTP_X_CW_SIGNATURE')
        if not isinstance(stamp,str) or len(stamp)!=10 or not stamp.isascii() or not stamp.isdigit():raise ValueError()
        now=timezone.now()
        if abs(now.timestamp()-int(stamp))>60:raise ValueError()
        header=request.META.get('HTTP_AUTHORIZATION','').split(' ')
        if len(header)!=2 or header[0]!='Bearer':raise ValueError()
        raw=request._request
        target=raw.get_full_path()
        message=request_bytes(raw.method,target,header[1],raw.body,nonce,stamp)
        verify_signature(session.device.public_key,sig,message)
        with transaction.atomic():
            # Align with the revocation/rotation lock order: account, then
            # session and joined device. A stale proof cannot reserve a nonce
            # after the account, session or key authority has been revoked.
            user=check_account(get_user_model().objects.select_for_update().filter(pk=session.user_id).first())
            now=timezone.now()
            if abs(now.timestamp()-int(stamp))>60:raise ValueError()
            current=TrustedSession.objects.select_for_update().select_related('device').filter(
                pk=session.pk,user=user,device__user=user,device_id=session.device_id,
                device__key_id=session.device.key_id,revoked_at__isnull=True,
                device__revoked_at__isnull=True,expires_at__gt=now).first()
            if (current is None or not hmac.compare_digest(current.password_marker,account_marker(user))
                    or not hmac.compare_digest(current.device.public_key,session.device.public_key)):
                raise ValueError()
            RequestReplay.objects.create(session=current,nonce=nonce,expires_at=now+timedelta(minutes=3))
    except (ValueError,TypeError,AttributeError,IntegrityError) as exc:raise AuthenticationFailed('Invalid, expired or replayed request proof') from exc
