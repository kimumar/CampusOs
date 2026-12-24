"""Opt-in provider integrity; not a remote Android Keystore key attestation."""
import os,secrets,json,re
from datetime import timedelta
from django.conf import settings
from django.db import transaction,IntegrityError
from django.utils import timezone
from rest_framework.decorators import api_view,permission_classes,throttle_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from accounts.auth_throttles import IntegrityThrottle
from .models import TrustedSession,TrustChallenge,TrustIntegrity,AppleAttestedKey
from .signing import b64,unb64
from .trust_rules055d import binding,play_verdict
from .trust052 import consume
from .apple_integrity055d import decode_object,validate_attestation,validate_assertion
from cryptography import x509
from .source_fetch051 import PinnedConnection,resolve_public

def session(request):
    sid=request.auth.get('cw_sid') if request.auth else None
    if not sid:return None
    return TrustedSession.objects.select_related('device').filter(pk=sid,user=request.user,revoked_at__isnull=True,device__revoked_at__isnull=True,expires_at__gt=timezone.now()).first()

def configured():return getattr(settings,'CW_INTEGRITY_ENABLED',False)

def verdict_current(verdict,device_key):
    from .distribution055f import provider_allowed
    profile=getattr(settings,'CW_TRUST_DISTRIBUTION','store')
    if not verdict or not provider_allowed(profile,verdict.provider):return False
    if verdict.provider=='private-key' or (verdict.provider=='play' and getattr(settings,'CW_ANDROID_HARDWARE_REQUIRED',False)):
        from .android_key055e import current_proof
        try:return bool(verdict.evidence.get('hardware_key_level') in ('tee','strongbox') and current_proof(device_key))
        except Exception:return False
    return True

@api_view(['POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([IntegrityThrottle])
def integrity_challenge(request):
    if not configured():return Response(status=404)
    s=session(request)
    if not s:return Response(status=403)
    existing=TrustIntegrity.objects.filter(session=s,expires_at__gt=timezone.now()+timedelta(minutes=5)).first()
    if verdict_current(existing,s.device.key_id):return Response({'valid':True})
    nonce=secrets.token_urlsafe(32)
    # Separate nonce from generic unauthenticated challenges; bind to session via digest.
    TrustChallenge.objects.create(nonce=nonce,key_id=s.device.key_id,purpose='integrity',expires_at=timezone.now()+timedelta(minutes=3))
    apple=AppleAttestedKey.objects.filter(device=s.device).first()
    return Response({'nonce':nonce,'binding':b64(binding(nonce,s.pk,s.device.key_id)),'apple_key_id':apple.key_id if apple else None,'distribution':getattr(settings,'CW_TRUST_DISTRIBUTION','store')})

def decode_play(token,package):
    import google.auth
    from google.auth.transport.requests import Request
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.]{2,199}',package) or not isinstance(token,str) or not 1<=len(token)<=65536:raise ValueError('Invalid Play token')
    # ADC should be a least-privilege service account configured by the owner.
    credentials,_=google.auth.default(scopes=['https://www.googleapis.com/auth/playintegrity'])
    credentials.refresh(Request())
    host='playintegrity.googleapis.com';conn=PinnedConnection(host,resolve_public(host)[0])
    try:
        conn.request('POST',f'/v1/{package}:decodeIntegrityToken',body=json.dumps({'integrity_token':token}),headers={'Authorization':'Bearer '+credentials.token,'Content-Type':'application/json','Accept-Encoding':'identity'})
        response=conn.getresponse()
        if response.status!=200:raise ValueError('Provider rejected integrity request')
        raw=response.read(262145)
        if len(raw)>262144:raise ValueError('Oversize provider response')
        return json.loads(raw)['tokenPayloadExternal']
    finally:conn.close()

@api_view(['POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([IntegrityThrottle])
def integrity_verify(request):
    if not configured():return Response(status=404)
    s=session(request)
    if not s:return Response(status=403)
    try:
        data=request.data;nonce=data.get('nonce');digest=binding(nonce,s.pk,s.device.key_id)
        # Device proof must cover the exact session-bound challenge. Provider verdict also covers it.
        key,_=consume(data,'integrity',digest.hex())
        if key!=s.device.key_id:raise ValueError('Wrong device')
        provider=data.get('provider');token=data.get('token')
        from .distribution055f import provider_allowed
        if not provider_allowed(getattr(settings,'CW_TRUST_DISTRIBUTION','store'),provider):raise ValueError('Unapproved distribution')
        if provider=='private-key':
            from .android_key055e import current_proof
            hardware=current_proof(s.device.key_id)
            if not hardware:raise ValueError('Verified hardware signing key required')
            with transaction.atomic():
                active=TrustedSession.objects.select_for_update().get(pk=s.pk,revoked_at__isnull=True,expires_at__gt=timezone.now(),device__revoked_at__isnull=True)
                TrustIntegrity.objects.update_or_create(session=active,defaults={'provider':'private-key','expires_at':min(timezone.now()+timedelta(hours=6),hardware.expires_at),'evidence':{'provider':'private-key','hardware_key_level':hardware.level}})
            return Response({'verified':True})
        if not isinstance(token,str) or len(token)>100000:raise ValueError('Invalid provider evidence')
        if provider=='play':
            hardware=None
            if getattr(settings,'CW_ANDROID_HARDWARE_REQUIRED',False):
                from .android_key055e import current_proof
                hardware=current_proof(s.device.key_id)
                if not hardware:raise ValueError('Hardware signing key not verified')
            package=os.environ.get('CW_PLAY_PACKAGE','');certs=set(filter(None,os.environ.get('CW_PLAY_CERTIFICATES','').split(',')))
            evidence=play_verdict(decode_play(token,package),package=package,expected_nonce=b64(digest),certificates=certs,now_ms=int(timezone.now().timestamp()*1000),minimum_version=int(os.environ.get('CW_PLAY_MIN_VERSION','1')))
            if hardware:evidence['hardware_key_level']=hardware.level
            with transaction.atomic():
                active=TrustedSession.objects.select_for_update().get(pk=s.pk,revoked_at__isnull=True,expires_at__gt=timezone.now())
                TrustIntegrity.objects.update_or_create(session=active,defaults={'provider':'play','expires_at':timezone.now()+timedelta(hours=6),'evidence':evidence})
        elif provider=='apple':
            from pathlib import Path
            app_id=os.environ.get('CW_APP_ATTEST_APP_ID','');key_id=data.get('apple_key_id')
            if not isinstance(key_id,str) or not 1<=len(key_id)<=100:raise ValueError('Invalid Apple key identifier')
            obj=decode_object(unb64(token))
            with transaction.atomic():
                active=TrustedSession.objects.select_for_update().get(pk=s.pk,revoked_at__isnull=True,expires_at__gt=timezone.now())
                existing=AppleAttestedKey.objects.select_for_update().filter(device=active.device).first()
                if existing:
                    if existing.key_id!=key_id:raise ValueError('Apple key replacement requires explicit recovery')
                    existing.counter=validate_assertion(obj,public_key=existing.public_key,client_hash=digest,app_id=app_id,last_counter=existing.counter);existing.save(update_fields=['counter'])
                else:
                    path=os.environ.get('CW_APP_ATTEST_ROOTS','')
                    if not path:raise ValueError('App Attest roots not configured')
                    roots=x509.load_pem_x509_certificates(Path(path).read_bytes())
                    public=validate_attestation(obj,key_id=key_id,client_hash=digest,app_id=app_id,roots=roots)
                    attested=AppleAttestedKey.objects.create(device=active.device,key_id=key_id,public_key=public)
                    from .apple_risk055f import capture
                    capture(attested,obj,digest)
                TrustIntegrity.objects.update_or_create(session=active,defaults={'provider':'apple','expires_at':timezone.now()+timedelta(hours=6),'evidence':{'provider':'apple'}})
        else:raise ValueError('Unsupported provider')
        return Response({'verified':True})
    except Exception:
        # Do not log provider tokens, keys or certificate contents. No positive verdict on failure.
        return Response({'detail':'Application integrity verification failed. Check supported installation and retry.'},status=403)
