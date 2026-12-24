"""Android-only restore credential ceremonies. No bearer/password backup.
Requires explicit RP/domain and signing origin configuration. User and device
locks serialize restore, logout and enrollment; one-time challenges are consumed
before verification and only a valid WebAuthn assertion can mint a session.
"""
import hmac
import json
import os
import secrets
from datetime import timedelta
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from accounts.auth_throttles import DeviceSecurityThrottle, RefreshIPThrottle, RefreshCredentialThrottle
from accounts.legacy_sessions_r57 import marker
from .models import AndroidRestoreCredentialR109 as Credential, TrustChallenge, TrustedDevice, TrustedSession
from .trust_primitives052 import device_id, token_digest


from .restore_rules_r109 import b64, decode, validate_config


def config():
    return validate_config(os.environ.get('CW_RESTORE_RP_ID',''),os.environ.get('CW_RESTORE_ANDROID_ORIGIN',''),os.environ.get('CW_PLAY_PACKAGE',''),trusted=getattr(settings,'CW_TRUST_ENABLED',False),proof=getattr(settings,'CW_REQUEST_PROOF_REQUIRED',False),enabled=os.environ.get('CW_RESTORE_ENABLED')=='1')


def invalid(): return Response({'detail':'Restore unavailable; use normal sign-in.'},status=401)


def revoke_restore(user,device=None):
    qs=Credential.objects.filter(user=user,revoked_at__isnull=True)
    if device is not None: qs=qs.filter(device=device)
    qs.update(revoked_at=timezone.now())


def challenge(key,purpose):
    nonce=secrets.token_urlsafe(32)
    TrustChallenge.objects.create(nonce=nonce,key_id=key,purpose=purpose,expires_at=timezone.now()+timedelta(minutes=3))
    return nonce


def use_challenge(nonce,key,purpose):
    if len(decode(nonce))!=32 or TrustChallenge.objects.filter(nonce=nonce,key_id=key,purpose=purpose,used_at__isnull=True,expires_at__gt=timezone.now()).update(used_at=timezone.now())!=1:
        raise ValueError('Expired or used challenge')
    return decode(nonce)


def payload(request):
    raw=request.data.get('credential')
    if not isinstance(raw,str) or not 1<=len(raw)<=16384: raise ValueError('Invalid credential')
    obj=json.loads(raw)
    if not isinstance(obj,dict) or obj.get('type')!='public-key': raise ValueError('Invalid credential')
    return raw,obj


def eligible(user):
    return user.is_active and user.email_verified and not user.is_staff and not user.is_superuser


def session(request, *, locked=False):
    sid=request.auth.get('cw_sid') if request.auth else None
    qs=TrustedSession.objects.select_related('device')
    if locked: qs=qs.select_for_update()
    row=qs.filter(pk=sid,user=request.user,device__user=request.user,device__revoked_at__isnull=True,revoked_at__isnull=True,expires_at__gt=timezone.now()).first() if sid else None
    if not row or request.auth.get('cw_device')!=row.device.key_id or not eligible(request.user) or not hmac.compare_digest(row.password_marker,marker(request.user)):
        raise ValueError('Invalid session')
    return row


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([DeviceSecurityThrottle])
def create_options(request):
    cfg=config()
    if not cfg or not request.is_secure(): return Response(status=404)
    try:
        row=session(request)
        nonce=challenge(token_digest(str(row.pk)),'restore_make')
        # Opaque account ID, not email or password. WebAuthn discoverable key.
        handle=b64(str(request.user.pk).encode('ascii'))
        return Response({'options':{'challenge':nonce,'rp':{'id':cfg[0],'name':'Campus Walk'},'user':{'id':handle,'name':handle,'displayName':'Campus Walk account'},'pubKeyCredParams':[{'type':'public-key','alg':-7},{'type':'public-key','alg':-257}],'authenticatorSelection':{'residentKey':'required','userVerification':'discouraged'},'attestation':'none','timeout':120000}})
    except (ValueError,TypeError,AttributeError): return invalid()


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([DeviceSecurityThrottle])
def create_finish(request):
    cfg=config()
    if not cfg or not request.is_secure(): return Response(status=404)
    try:
        from webauthn import verify_registration_response
        _,obj=payload(request); row=session(request)
        nonce=use_challenge(request.data.get('challenge'),token_digest(str(row.pk)),'restore_make')
        verified=verify_registration_response(credential=obj,expected_challenge=nonce,expected_rp_id=cfg[0],expected_origin=cfg[1],require_user_verification=False)
        cid=b64(verified.credential_id)
        if len(cid)>1024 or len(verified.credential_public_key)>4096: raise ValueError('Oversize credential')
        with transaction.atomic():
            user=get_user_model().objects.select_for_update().get(pk=request.user.pk)
            if not eligible(user) or not hmac.compare_digest(marker(user),marker(request.user)): return invalid()
            row=session(request,locked=True)
            if Credential.objects.filter(credential_id=cid).exists(): return invalid()
            revoke_restore(user,row.device)
            Credential.objects.create(credential_id=cid,user=user,device=row.device,source_session=row,public_key=verified.credential_public_key,sign_count=verified.sign_count,account_marker=marker(user),expires_at=row.expires_at)
        return Response({'registered':True})
    except Exception: return invalid() # malformed native data, missing verifier, revoked session: fail closed


@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([DeviceSecurityThrottle])
def get_options(request):
    cfg=config()
    if not cfg or not request.is_secure(): return Response(status=404)
    try:
        nonce=challenge(device_id(request.data.get('public_key')),'restore_get')
        return Response({'options':{'challenge':nonce,'rpId':cfg[0],'allowCredentials':[],'userVerification':'discouraged','timeout':120000}})
    except (ValueError,TypeError,AttributeError): return invalid()


@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([DeviceSecurityThrottle])
def get_finish(request):
    cfg=config()
    if not cfg or not request.is_secure(): return Response(status=404)
    try:
        from webauthn import verify_authentication_response
        from .trust052 import consume,start_session,token_response
        raw,obj=payload(request)
        key,public=consume(request.data,'restore_get',token_digest(raw))
        cid=b64(decode(obj.get('rawId')))
        if cid!=obj.get('id'): raise ValueError('Mismatched identifier')
        initial=Credential.objects.filter(credential_id=cid).values('user_id').first()
        if not initial:return invalid()
        with transaction.atomic():
            user=get_user_model().objects.select_for_update().get(pk=initial['user_id'])
            row=Credential.objects.select_for_update().select_related('device','source_session').get(credential_id=cid,user=user)
            if not eligible(user) or row.revoked_at or row.expires_at<=timezone.now() or row.device.revoked_at or row.device.user_id!=user.pk or not hmac.compare_digest(row.account_marker,marker(user)): return invalid()
            if row.source_session.revoked_at or row.source_session.expires_at<=timezone.now() or row.source_session.user_id!=user.pk or row.source_session.device_id!=row.device_id or not hmac.compare_digest(row.source_session.password_marker,marker(user)):return invalid()
            if getattr(settings,'CW_ANDROID_HARDWARE_REQUIRED',False):
                from .android_key055e import current_proof
                if not current_proof(key):return invalid()
            if decode(obj['response']['userHandle'])!=str(user.pk).encode('ascii'):return invalid()
            verified=verify_authentication_response(credential=obj,expected_challenge=decode(request.data['nonce']),expected_rp_id=cfg[0],expected_origin=cfg[1],credential_public_key=bytes(row.public_key),credential_current_sign_count=row.sign_count,require_user_verification=False)
            if b64(verified.credential_id)!=cid:return invalid()
            # Replace the proven source device in the same atomic transaction.
            # If enrollment fails, rollback its retirement. No third device slot.
            if key!=row.device.key_id:
                TrustedDevice.objects.filter(pk=row.device_id,user=user,revoked_at__isnull=True).update(revoked_at=timezone.now())
                TrustedSession.objects.filter(device_id=row.device_id,user=user,revoked_at__isnull=True).update(revoked_at=timezone.now())
                revoke_restore(user, row.device)
                from .account_trust055e import bump_entitlement
                bump_entitlement(user)
            tokens=start_session(user,key,public,'Restored Android device')
            row.revoked_at=timezone.now();row.sign_count=verified.new_sign_count;row.save(update_fields=['revoked_at','sign_count'])
        return token_response(tokens)
    except Exception:return invalid()


@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([RefreshIPThrottle, RefreshCredentialThrottle])
def logout_refresh(request):
    from .trust052 import consume, enabled
    from rest_framework_simplejwt.tokens import RefreshToken
    if not enabled():return Response(status=404)
    try:
        raw=request.data.get('refresh'); digest=token_digest(raw)
        key,_=consume(request.data,'logout',digest); old=RefreshToken(raw)
        with transaction.atomic():
            user=get_user_model().objects.select_for_update().get(pk=old['user_id'])
            row=TrustedSession.objects.select_for_update().select_related('device').get(pk=old['cw_sid'],user=user,device__user=user)
            if key!=row.device.key_id or old.get('cw_device')!=key:return invalid()
            if row.revoked_at:return Response({'revoked':True})
            if not hmac.compare_digest(row.refresh_digest,digest) and not hmac.compare_digest(row.rotation_previous_digest,digest):return invalid()
            from .trust_rotation_r204 import clear as clear_rotation
            clear_rotation(row)
            row.revoked_at=timezone.now();row.save(update_fields=['revoked_at'])
            revoke_restore(user,row.device)
            from .account_trust055e import bump_entitlement
            bump_entitlement(user)
        return Response({'revoked':True})
    except Exception:return invalid()


def asset_links(request):
    """Public Digital Asset Links for the configured release signer only."""
    from django.http import JsonResponse, Http404
    cfg=config()
    if not cfg or request.get_host().split(':',1)[0].lower()!=cfg[0]:raise Http404()
    fingerprint=':'.join(f'{b:02X}' for b in decode(cfg[1].split(':',2)[-1]))
    return JsonResponse([{'relation':['delegate_permission/common.get_login_creds'],'target':{'namespace':'android_app','package_name':os.environ['CW_PLAY_PACKAGE'],'sha256_cert_fingerprints':[fingerprint]}}],safe=False)
