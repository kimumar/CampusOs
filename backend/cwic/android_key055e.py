"""Fresh key enrollment; evidence does not grant account access."""
import os,secrets,re,hashlib,json
from functools import lru_cache
from datetime import timedelta
from pathlib import Path
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from rest_framework.decorators import api_view,permission_classes,authentication_classes,throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from accounts.auth_throttles import DeviceSecurityThrottle
from cryptography import x509
from .models import AndroidKeyAttestation,TrustChallenge
from .android_attest055e import verify_chain,enrollment_challenge
from .trust_primitives052 import device_id,verify_signature
from .signing import unb64,b64
from .source_fetch051 import fetch_json

def revocations():
    value=cache.get('cw:android-attestation:revocations')
    if value is None:
        result=fetch_json('https://android.googleapis.com/attestation/status',{'android.googleapis.com'})
        value=result.get('entries')
        if not isinstance(value,dict) or any(not isinstance(k,str) or not re.fullmatch('[0-9a-fA-F]+',k) or not isinstance(v,dict) for k,v in value.items()):raise ValueError('Invalid revocation list')
        value={k.lower().lstrip('0') or '0':v for k,v in value.items()}
        cache.set('cw:android-attestation:revocations',value,3600)
    return value

@lru_cache(maxsize=8)
def _root_policy(path,mtime,size,package,digests):
    raw=Path(path).read_bytes()
    if not 1<=len(raw)<=262144:raise ValueError('Invalid root file size')
    roots=x509.load_pem_x509_certificates(raw)
    digest=hashlib.sha256(raw+b'\0'+json.dumps([package,digests],separators=(',',':')).encode()).hexdigest()
    return roots,digest

def root_policy():
    path=Path(os.environ['CW_ANDROID_ATTEST_ROOTS']);stat=path.stat()
    package=os.environ['CW_PLAY_PACKAGE'];digests=tuple(sorted(set(os.environ['CW_ANDROID_SIGNING_SHA256'].lower().split(','))))
    if not package or not digests or any(not re.fullmatch('[a-f0-9]{64}',x) for x in digests):raise ValueError('Invalid attestation configuration')
    roots,digest=_root_policy(str(path),stat.st_mtime_ns,stat.st_size,package,digests)
    return roots,digest,package,set(digests)

def current_proof(key):
    row=AndroidKeyAttestation.objects.filter(key_id=key,expires_at__gt=timezone.now()).first()
    if not row or row.policy_digest!=root_policy()[1]:return None
    if any(serial in revocations() for serial in row.serials):return None
    return row

@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([DeviceSecurityThrottle])
def android_challenge(request):
    if not getattr(settings,'CW_ANDROID_KEY_ATTESTATION',False):return Response(status=404)
    nonce=secrets.token_urlsafe(32)
    TrustChallenge.objects.create(nonce=nonce,key_id='android-enroll',purpose='android_key',expires_at=timezone.now()+timedelta(minutes=5))
    return Response({'nonce':nonce})

@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([DeviceSecurityThrottle])
def android_verify(request):
    if not getattr(settings,'CW_ANDROID_KEY_ATTESTATION',False):return Response(status=404)
    try:
        public=request.data.get('public_key');key=device_id(public)
        nonce=request.data.get('nonce');sig=request.data.get('signature')
        if not isinstance(nonce,str) or not re.fullmatch('[A-Za-z0-9_-]{43}',nonce):raise ValueError()
        verify_signature(public,sig,('CampusWalk/android-key/v1\n'+nonce+'\n'+key).encode('ascii'))
        # A previously verified key can be checked again without replacing it. The
        # original challenge cannot enroll a different key or extend certificate validity.
        now=timezone.now()
        if TrustChallenge.objects.filter(nonce=nonce,purpose='android_key',key_id='android-enroll',used_at__isnull=True,expires_at__gt=now).update(used_at=now,key_id=key)!=1:raise ValueError('Expired enrollment challenge')
        if current_proof(key):return Response({'verified':True})
        # Retrying after a lost response or provider outage must not destroy a key.
        # The original challenge is trusted only when it was issued by this server
        # and already bound to this exact key, or saved after successful verification.
        chain=request.data.get('chain');original=b64(enrollment_challenge(chain))
        prior=AndroidKeyAttestation.objects.filter(key_id=key,enrollment_nonce=original).exists()
        recent=TrustChallenge.objects.filter(nonce=original,purpose='android_key',key_id=key,used_at__gte=now-timedelta(minutes=30),used_at__lte=now).exists()
        if original!=nonce and not prior and not recent:raise ValueError('Unrecognized original enrollment challenge')
        roots,policy,package,digests=root_policy()
        evidence=verify_chain(chain,roots=roots,revoked=revocations(),public=public,challenge=unb64(original),package=package,signing_digests=digests)
        AndroidKeyAttestation.objects.update_or_create(key_id=key,defaults={**evidence,'enrollment_nonce':original,'policy_digest':policy})
        return Response({'verified':True})
    except Exception:
        return Response({'detail':'Hardware key verification failed. Existing accounts are not deleted; use approved recovery if a new key is needed.'},status=403)
