"""Validate App Attest CMS receipts against explicitly configured Apple roots.
Conservative DER parser; no unsigned metrics accepted. Provider format interoperability
must be tested using real receipts before the optional risk feature is enabled.
"""
import base64,subprocess,re,os
from pathlib import Path
from datetime import datetime,timedelta,timezone
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from .android_attest055e import val,single,items,integer

MAX_RECEIPT=65536

def signed_payload(receipt,roots,openssl):
    if not isinstance(receipt,bytes) or not 1<=len(receipt)<=MAX_RECEIPT:raise ValueError('Invalid receipt size')
    path=Path(openssl);root=Path(roots)
    if not path.is_absolute() or not path.is_file() or not root.is_absolute() or not root.is_file():raise ValueError('Configure absolute OpenSSL and pinned root paths')
    result=subprocess.run([str(path),'cms','-verify','-binary','-inform','DER','-CAfile',str(root),'-no-CApath','-no-CAstore','-purpose','any','-verify_retcode'],input=receipt,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=12,check=False)
    if result.returncode!=0 or not 1<=len(result.stdout)<=MAX_RECEIPT:raise ValueError('Invalid CMS signature or chain')
    return result.stdout

def fields(payload):
    result={}
    for entry in items(val(single(payload),17,True)):
        parts=items(val(entry,16,True))
        if len(parts)!=3:raise ValueError('Invalid receipt attribute')
        key=integer(parts[0]);version=integer(parts[1]);value=val(parts[2],4)
        if key in result or version!=1 or not value:raise ValueError('Invalid receipt attribute')
        result[key]=value
    return result

def text(raw):
    # Apple receipts contain textual fields in octet strings; accept DER-wrapped
    # UTF8/IA5 strings and raw UTF8, but never arbitrary nested structures.
    try:
        item=single(raw)
        if item[:3] in ((0,False,12),(0,False,22)):raw=item[3]
    except ValueError:pass
    return raw.decode('utf-8','strict')

def date(raw):
    value=datetime.fromisoformat(text(raw).replace('Z','+00:00'))
    if value.tzinfo is None:raise ValueError('Timezone required')
    return value.astimezone(timezone.utc)

def public_der(value):
    candidates=[value]
    try:candidates.append(base64.b64decode(text(value),validate=True))
    except (ValueError,UnicodeError):pass
    for candidate in candidates:
        try:key=serialization.load_der_public_key(candidate)
        except ValueError:
            try:key=x509.load_der_x509_certificate(candidate).public_key()
            except ValueError:continue
        return key.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
    raise ValueError('Invalid receipt public key')

def parse(payload,*,app_id,public_key,kind,now,client_hash=None):
    data=fields(payload)
    if kind not in ('ATTEST','RECEIPT') or text(data[2])!=app_id or text(data[6])!=kind:raise ValueError('Wrong receipt identity/type')
    key=serialization.load_pem_public_key(public_key.encode('ascii')).public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
    if public_der(data[3])!=key:raise ValueError('Receipt key mismatch')
    if client_hash is not None:
        raw=data[4]
        if raw!=client_hash and text(raw).lower()!=client_hash.hex():raise ValueError('Receipt challenge mismatch')
    created=date(data[12]);expires=date(data[21]);not_before=date(data[19]) if 19 in data else created
    if not now-timedelta(minutes=5)<=created<=now+timedelta(seconds=15) or expires<=now or not created<=not_before<expires:raise ValueError('Invalid receipt lifecycle')
    metric=None
    if kind=='RECEIPT':
        value=text(data[17]);
        if not re.fullmatch('[0-9]{1,7}',value):raise ValueError('Invalid signed risk metric')
        metric=int(value)
    elif 17 in data:raise ValueError('Unexpected initial risk metric')
    return {'created':created,'expires':expires,'not_before':not_before,'metric':metric}
