"""Optional, bounded, server-to-server fraud assessment. Risk is advisory only;
never automatically bans an account or spends money. Encrypted receipts are not
registered in Django admin. Source follows Apple's App Attest receipt lifecycle.
"""
import base64,os,time,secrets
from pathlib import Path
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from cryptography.fernet import Fernet
from .models import AppleRiskReceipt,DomainEvent
from .source_fetch051 import PinnedConnection,resolve_public
from .apple_receipt_rules055f import parse,signed_payload,MAX_RECEIPT

def configured():return os.environ.get('CW_APPLE_RISK_ENABLED','0')=='1'
def cipher():return Fernet(os.environ['CW_APPLE_RISK_KEY'].encode())
def validate(raw,key,kind,client_hash=None):
    payload=signed_payload(raw,os.environ['CW_APPLE_RECEIPT_ROOTS'],os.environ['CW_OPENSSL_PATH'])
    return parse(payload,app_id=os.environ['CW_APP_ATTEST_APP_ID'],public_key=key.public_key,kind=kind,now=timezone.now(),client_hash=client_hash)

def capture(key,obj,client_hash):
    if not configured():return
    raw=obj['attStmt']['receipt'];fields=validate(raw,key,'ATTEST',client_hash)
    AppleRiskReceipt.objects.update_or_create(key=key,defaults={'encrypted_receipt':cipher().encrypt(raw).decode(),'created_at':fields['created'],'expires_at':fields['expires'],'next_due':fields['not_before'],'metric':None,'failures':0,'last_error':''})

def fetch(raw):
    import jwt
    host='data.appattest.apple.com' # production verifier; development attestations are not accepted by this candidate
    now=int(time.time());token=jwt.encode({'iss':os.environ['CW_APPLE_TEAM_ID'],'iat':now},Path(os.environ['CW_APPLE_DEVICECHECK_KEY_FILE']).read_bytes(),algorithm='ES256',headers={'kid':os.environ['CW_APPLE_DEVICECHECK_KEY_ID']})
    conn=PinnedConnection(host,resolve_public(host)[0])
    try:
        conn.request('POST','/v1/attestationData',body=base64.b64encode(raw),headers={'Authorization':token,'Content-Type':'application/octet-stream','Accept-Encoding':'identity'})
        response=conn.getresponse();payload=response.read(MAX_RECEIPT*2+1)
        if response.status==304:return None
        if response.status!=200 or len(payload)>MAX_RECEIPT*2:raise ValueError('Receipt refresh rejected')
        result=base64.b64decode(payload.strip(),validate=True)
        if not 1<=len(result)<=MAX_RECEIPT:raise ValueError('Receipt too large')
        return result
    finally:conn.close()

def refresh(limit=20):
    if not configured():return {'disabled':True}
    if type(limit) is not int or not 1<=limit<=50:raise ValueError('Invalid refresh limit')
    now=timezone.now();summary={'checked':0,'updated':0,'failed':0,'not_due':0,'risk_review':0}
    ids=list(AppleRiskReceipt.objects.filter(next_due__lte=now,expires_at__gt=now,key__device__revoked_at__isnull=True).order_by('next_due').values_list('pk',flat=True)[:limit])
    for pk in ids:
        # Short conditional claim, outside provider I/O. Expired claim is recoverable.
        with transaction.atomic():
            row=AppleRiskReceipt.objects.select_for_update().select_related('key').filter(pk=pk,next_due__lte=now,expires_at__gt=now,key__device__revoked_at__isnull=True).first()
            if not row:continue
            row.next_due=now+timedelta(minutes=30);row.save(update_fields=['next_due'])
            before=row.encrypted_receipt
        summary['checked']+=1
        try:
            raw=fetch(cipher().decrypt(before.encode()))
            if raw is None:summary['not_due']+=1;continue
            result=validate(raw,row.key,'RECEIPT');threshold=int(os.environ.get('CW_APPLE_RISK_REVIEW_THRESHOLD','10'))
            if not 1<=threshold<=1000000:raise ValueError('Invalid risk threshold')
            with transaction.atomic():
                if AppleRiskReceipt.objects.filter(pk=pk,encrypted_receipt=before).update(encrypted_receipt=cipher().encrypt(raw).decode(),created_at=result['created'],expires_at=result['expires'],next_due=max(result['not_before'],timezone.now()+timedelta(minutes=30)),metric=result['metric'],failures=0,last_error=''):
                    summary['updated']+=1
                    if result['metric']>=threshold:
                        DomainEvent.objects.create(key='trust:apple-risk:'+secrets.token_hex(16),kind='trust.apple_risk_review',payload={'account':str(row.key.device.user_id),'metric':result['metric']});summary['risk_review']+=1
        except Exception as error:
            summary['failed']+=1;failures=min(row.failures+1,20)
            AppleRiskReceipt.objects.filter(pk=pk,encrypted_receipt=before).update(failures=failures,last_error=type(error).__name__[:60],next_due=timezone.now()+timedelta(minutes=min(1440,30*2**min(failures,6))))
    return summary
