"""Compatibility bearer sessions; trusted-device mode is never bypassed.
Old untracked tokens require a one-time password sign-in after this upgrade.
A replayed rotating refresh revokes the entire compatibility session.
"""
import hashlib
import hmac
from datetime import timedelta, datetime, timezone as utc
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.settings import api_settings
from .models import StudentUser, LegacyMobileSession


def digest(raw):
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def marker(user):
    # Bind to all fields relevant to account security, not just password.
    from django.utils.crypto import salted_hmac
    return salted_hmac('campuswalk.legacy-session.r57', repr((user.password, user.email, user.is_active, user.email_verified, user.is_staff, user.is_superuser)), algorithm='sha256').hexdigest()


def check_mode(token=None):
    if (getattr(settings, 'CW_TRUST_REQUIRED', False) or getattr(settings, 'CW_REQUEST_PROOF_REQUIRED', False) or getattr(settings, 'CW_INTEGRITY_REQUIRED', False)
            or (token is not None and (token.get('cw_sid') or token.get('cw_device') or not token.get('cw_legacy_sid')))):
        raise AuthenticationFailed('Sign in with the current Campus Walk authentication flow')


def pair(user, session):
    refresh = RefreshToken.for_user(user)
    refresh['cw_legacy_sid'] = str(session.pk)
    refresh.set_exp(lifetime=timedelta(days=30))
    raw = str(refresh)
    session.refresh_digest = digest(raw)
    session.expires_at = datetime.fromtimestamp(refresh['exp'], utc.utc)
    session.save(update_fields=['refresh_digest', 'expires_at'])
    return {'access': str(refresh.access_token), 'refresh': raw, 'account_id': str(user.pk)}


@transaction.atomic
def start(user):
    from .authentication056 import check_account
    check_mode()
    expected = marker(user)
    user = check_account(StudentUser.objects.select_for_update().get(pk=user.pk))
    if not hmac.compare_digest(expected, marker(user)):
        raise AuthenticationFailed('Account changed; sign in again')
    LegacyMobileSession.objects.filter(user=user,expires_at__lte=timezone.now()).delete()
    if getattr(settings, 'CW_TRUST_ENABLED', False):
        from cwic.models import TrustedSession
        TrustedSession.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=timezone.now())
        from cwic.restore_r109 import revoke_restore
        revoke_restore(user)
    session = LegacyMobileSession.objects.create(user=user, password_marker=expected, refresh_digest='', expires_at=timezone.now())
    return pair(user, session)


def session_for(user, token, *, lock=False):
    check_mode(token)
    rows = LegacyMobileSession.objects
    if lock:
        rows = rows.select_for_update()
    try:
        session = rows.get(pk=token['cw_legacy_sid'], user=user, revoked_at__isnull=True, expires_at__gt=timezone.now())
    except (LegacyMobileSession.DoesNotExist, KeyError, ValueError, TypeError, ValidationError):
        raise AuthenticationFailed('Session revoked or expired')
    if not hmac.compare_digest(session.password_marker, marker(user)):
        raise AuthenticationFailed('Account changed; sign in again')
    return session


def rotate(raw):
    from .authentication056 import check_account
    token = RefreshToken(raw)
    check_mode(token)
    replay = False
    with transaction.atomic():
        try:
            user = check_account(StudentUser.objects.select_for_update().get(**{api_settings.USER_ID_FIELD: token[api_settings.USER_ID_CLAIM]}))
        except (StudentUser.DoesNotExist, KeyError, ValueError, TypeError, ValidationError):
            raise AuthenticationFailed('Account verification required')
        session = session_for(user, token, lock=True)
        if not hmac.compare_digest(session.refresh_digest, digest(raw)):
            session.revoked_at = timezone.now()
            session.save(update_fields=['revoked_at'])
            replay = True
        else:
            result = pair(user, session)
    # Raise outside atomic so replay revocation is committed.
    if replay:
        raise AuthenticationFailed('Session replay detected; sign in again')
    return result


@transaction.atomic
def revoke(raw):
    """Permit logout using signed refresh even when its access token expired."""
    token = RefreshToken(raw)
    check_mode(token)
    try:
        user = StudentUser.objects.select_for_update().get(**{api_settings.USER_ID_FIELD: token[api_settings.USER_ID_CLAIM]})
        session = LegacyMobileSession.objects.select_for_update().get(pk=token['cw_legacy_sid'], user=user)
    except (StudentUser.DoesNotExist, LegacyMobileSession.DoesNotExist, KeyError, ValueError, TypeError, ValidationError):
        raise AuthenticationFailed('Session unavailable')
    if session.revoked_at is None:
        session.revoked_at = timezone.now()
        session.save(update_fields=['revoked_at'])
    return {'revoked': True}
